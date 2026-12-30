from __future__ import annotations

import asyncio
from pathlib import Path

from app.llm.providers import LLMProvider
from app.llm.verifier import normalize_verification_output, verify_claim
from app.rag.chunker import chunk_text
from app.rag.retriever import index_articles, retrieve
from app.rag.store import HybridEvidenceStore
from app.schemas import EvidenceItem, RAGStatsOut, VerificationReportOut


class _MalformedProvider(LLMProvider):
    name = "mock_malformed"

    async def generate_json(self, system_prompt: str, user_prompt: str, context=None) -> str:
        return "```json\n{\"verdict\": \"TOTALLY_BOGUS\", \"confidence\": 999, \"summary\": \"Check [99] and [1].\", \"key_claims\": [{\"claim\": \"Claim A\", \"status\": \"true\", \"citations\": [1, 42]}]}\n```"


class _BrokenProvider(LLMProvider):
    name = "mock_broken"

    async def generate_json(self, system_prompt: str, user_prompt: str, context=None) -> str:
        raise RuntimeError("Simulated LLM outage")


def test_chunker_bounds_and_overlap() -> None:
    text = " ".join(
        f"Sentence number {i} describes renewable energy policy updates and grid reliability."
        for i in range(40)
    )
    chunks = chunk_text(text, max_chars=400, overlap=80)
    assert len(chunks) >= 4
    assert all(len(c) <= 400 for c in chunks)


def test_store_persistence_idempotency_and_diversity(tmp_path: Path) -> None:
    index_dir = tmp_path / "persisted_rag"
    store = HybridEvidenceStore(index_dir=index_dir, auto_configure_dense=False)

    articles = [
        {
            "title": "Central Bank Raises Interest Rate Forecast",
            "url": "https://source-a.example/rates-1",
            "source_name": "Source A",
            "full_text": "Central bank policymakers raised interest rate forecasts citing inflation pressures. " * 15,
        },
        {
            "title": "Independent Analysts Review Interest Rate Forecast",
            "url": "https://source-b.example/rates-2",
            "source_name": "Source B",
            "full_text": "Analysts confirmed the central bank interest rate forecast reflects resilient labor data.",
        },
    ]

    added_first = index_articles(articles, store=store, max_chars=300, overlap=60)
    assert added_first >= 3
    stats_after_first = RAGStatsOut.model_validate(store.stats())
    assert stats_after_first.live_news_chunks == added_first

    # Re-indexing exact same articles must be idempotent (no duplicate chunk inflation).
    index_articles(articles, store=store, max_chars=300, overlap=60)
    stats_after_second = RAGStatsOut.model_validate(store.stats())
    assert stats_after_second.live_news_chunks == stats_after_first.live_news_chunks

    # Reload from disk and verify persistence.
    reloaded = HybridEvidenceStore(index_dir=index_dir, auto_configure_dense=False)
    assert reloaded.stats()["total_chunks"] == stats_after_first.total_chunks

    # Source diversity cap (max_per_source=1) should return distinct sources.
    hits = retrieve("central bank interest rate forecast", top_k=4, max_per_source=1, store=reloaded)
    assert len(hits) >= 2
    for h in hits:
        EvidenceItem.model_validate(h)
    sources = [h["source_name"] for h in hits]
    assert len(sources) == len(set(sources))

    # exclude_url should filter out self-matches.
    filtered = retrieve(
        "central bank interest rate forecast",
        top_k=4,
        exclude_url="https://source-a.example/rates-1",
        store=reloaded,
    )
    assert all(h["url"] != "https://source-a.example/rates-1" for h in filtered)


def test_normalize_verification_defends_against_malformed_output() -> None:
    evidence = [
        {
            "source_title": "Official Statement",
            "source_name": "Example News",
            "url": "https://example.com/1",
            "corpus_type": "live_news",
            "snippet": "Official statement confirms the policy change.",
            "similarity_score": 0.85,
            "known_label": None,
        }
    ]
    raw = (
        '{"verdict": "INVALID_ENUM", "confidence": 250, '
        '"summary": "Claim cites [1] and bogus [99].", '
        '"key_claims": [{"claim": "Policy changed", "status": "true", "citations": [1, 99]}]}'
    )
    normalized = normalize_verification_output(raw, evidence=evidence, provider_used="test_llm")
    report = VerificationReportOut.model_validate(normalized)
    assert report.verdict == "insufficient_evidence"
    assert report.confidence == 100
    assert "[99]" not in report.summary
    assert report.key_claims[0].status == "supported"
    assert report.key_claims[0].citations == [1]
    assert len(report.limitations) >= 1


def test_verify_claim_fallback_and_unreachable_ollama() -> None:
    evidence = [
        {
            "source_title": "Fact-Check Statement",
            "source_name": "PolitiFact / LIAR Corpus",
            "url": None,
            "corpus_type": "liar_factcheck",
            "snippet": "Miracle cure reverses all illness overnight.",
            "similarity_score": 0.78,
            "known_label": "pants-fire",
        }
    ]
    ml_result = {
        "label": "misleading",
        "credibility_score": 0.25,
        "confidence": "high",
        "model_name": "MultinomialNB",
        "top_positive_terms": [],
        "top_negative_terms": [{"term": "miracle", "weight": -0.4}],
    }

    report_raw = asyncio.run(
        verify_claim(
            text="Miracle cure reverses all illness overnight.",
            evidence=evidence,
            ml_result=ml_result,
            provider_override="fallback",
        )
    )
    report = VerificationReportOut.model_validate(report_raw)
    assert report.provider_used == "fallback_extractive"
    assert report.verdict == "likely_misleading"
    assert 0 <= report.confidence <= 100

    # Unreachable Ollama URL should gracefully fall back without raising.
    import os

    prev_url = os.environ.get("OLLAMA_BASE_URL")
    os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:1"
    try:
        ollama_report = asyncio.run(
            verify_claim(
                text="Routine municipal budget hearing scheduled for Friday.",
                evidence=[],
                ml_result=ml_result,
                provider_override="ollama",
            )
        )
        validated = VerificationReportOut.model_validate(ollama_report)
        assert validated.provider_used == "fallback_extractive"
        assert validated.verdict == "insufficient_evidence"
    finally:
        if prev_url is None:
            os.environ.pop("OLLAMA_BASE_URL", None)
        else:
            os.environ["OLLAMA_BASE_URL"] = prev_url
