"""Strict, citation-grounded fact-checking prompts for LLM verification."""

from __future__ import annotations

from typing import Any

VERDICT_VALUES: tuple[str, ...] = (
    "likely_credible",
    "mixed_or_unverified",
    "likely_misleading",
    "insufficient_evidence",
)

CLAIM_STATUS_VALUES: tuple[str, ...] = (
    "supported",
    "partially_supported",
    "unverified",
    "contradicted",
    "insufficient_evidence",
)

FACT_CHECK_SYSTEM_PROMPT = """You are an impartial, rigorous investigative fact-checker for SwanNews.
Your job is to evaluate a submitted headline, claim, or news article using ONLY the provided numbered evidence items ([1], [2], ...) and the statistical ML signal summary.

STRICT RULES:
1. Return a SINGLE valid JSON object only. Do not include markdown fences or text outside JSON.
2. Adopt a calm, neutral, journalistic tone. Never use sensational or partisan language.
3. Ground every factual assessment in the provided evidence list using numbered inline citations like [1] or [2].
4. NEVER fabricate URLs, publication names, dates, quotes, facts, or citation numbers not present in the provided evidence.
5. Exercise epistemic humility:
   - A text-only ML credibility score is a statistical linguistic heuristic, NOT ground truth.
   - Distinguish live news corroboration (`live_news`) from historical rated claims (`liar_factcheck`).
   - Do not assume a claim is true simply because no contradicting evidence was retrieved.
   - When evidence is sparse, indirect, or absent, choose "insufficient_evidence" or "mixed_or_unverified" and reflect lower confidence.

REQUIRED JSON SCHEMA:
{
  "verdict": "likely_credible" | "mixed_or_unverified" | "likely_misleading" | "insufficient_evidence",
  "confidence": <integer 0 to 100>,
  "summary": "<2-3 concise neutral sentences citing evidence markers like [1], [2]>",
  "key_claims": [
    {
      "claim": "<specific atomic claim extracted from the submitted text>",
      "status": "supported" | "partially_supported" | "unverified" | "contradicted" | "insufficient_evidence",
      "citations": [<1-based integer indices referencing provided evidence>]
    }
  ],
  "reasoning_points": [
    "<concise evidence-backed reasoning point with [n] citations>"
  ],
  "limitations": [
    "<explicit caveat, including text-only ML limitations and any evidence gaps>"
  ]
}"""


def _format_ml_summary(ml_result: dict[str, Any] | None) -> str:
    if not ml_result:
        return "Unavailable (no ML score provided)."

    label = ml_result.get("label", "unknown")
    score = ml_result.get("credibility_score")
    conf = ml_result.get("confidence", "unknown")
    model = ml_result.get("model_name", "text-only classifier")

    score_str = f"{float(score):.2f}" if isinstance(score, (int, float)) else "n/a"
    pos_terms = [
        str(item.get("term"))
        for item in (ml_result.get("top_positive_terms") or [])[:5]
        if isinstance(item, dict) and item.get("term")
    ]
    neg_terms = [
        str(item.get("term"))
        for item in (ml_result.get("top_negative_terms") or [])[:5]
        if isinstance(item, dict) and item.get("term")
    ]

    lines = [
        f"- Model: {model} (statistical text-only heuristic — NOT ground truth)",
        f"- Prediction: {label} (credibility_score={score_str}, confidence={conf})",
    ]
    if pos_terms:
        lines.append(f"- Terms leaning credible: {', '.join(pos_terms)}")
    if neg_terms:
        lines.append(f"- Terms leaning misleading: {', '.join(neg_terms)}")
    return "\n".join(lines)


def _format_evidence_block(evidence: list[dict[str, Any]]) -> str:
    if not evidence:
        return "No external evidence chunks were retrieved."

    blocks: list[str] = []
    for idx, item in enumerate(evidence, start=1):
        corpus = item.get("corpus_type", "live_news")
        source = item.get("source_name", "Unknown Source")
        title = item.get("source_title", "Untitled")
        pub = item.get("published_at") or "date unknown"
        sim = item.get("similarity_score")
        sim_str = f"{float(sim):.2f}" if isinstance(sim, (int, float)) else "n/a"
        known_label = item.get("known_label")
        snippet = str(item.get("snippet") or "").strip()[:800]

        header = f"[{idx}] ({corpus}) {source} — \"{title}\" | date={pub} | relevance={sim_str}"
        if known_label:
            header += f" | historical_rating={known_label}"
        blocks.append(f"{header}\n    Excerpt: {snippet}")

    return "\n\n".join(blocks)


def build_fact_check_user_prompt(
    text: str,
    title: str | None = None,
    source_url: str | None = None,
    source_name: str | None = None,
    evidence: list[dict[str, Any]] | None = None,
    ml_result: dict[str, Any] | None = None,
) -> str:
    """Construct the user prompt containing claim metadata, ML summary, and numbered evidence."""
    clipped_text = (text or "").strip()[:4500]
    meta_lines: list[str] = []
    if title:
        meta_lines.append(f"Title: {title.strip()[:300]}")
    if source_name:
        meta_lines.append(f"Submitted Source: {source_name.strip()[:120]}")
    if source_url:
        meta_lines.append(f"Submitted URL: {source_url.strip()[:300]}")
    meta_section = "\n".join(meta_lines) if meta_lines else "Metadata: None provided."

    ev_list = evidence or []
    return (
        "Evaluate the following submission and return ONLY the JSON report.\n\n"
        f"=== SUBMISSION ===\n{meta_section}\n\nText:\n{clipped_text}\n\n"
        f"=== STATISTICAL ML SIGNAL (NOT GROUND TRUTH) ===\n{_format_ml_summary(ml_result)}\n\n"
        f"=== RETRIEVED EVIDENCE ({len(ev_list)} items) ===\n{_format_evidence_block(ev_list)}\n\n"
        f"Remember: only cite indices [1] through [{len(ev_list)}]"
        if ev_list
        else (
            "Evaluate the following submission and return ONLY the JSON report.\n\n"
            f"=== SUBMISSION ===\n{meta_section}\n\nText:\n{clipped_text}\n\n"
            f"=== STATISTICAL ML SIGNAL (NOT GROUND TRUTH) ===\n{_format_ml_summary(ml_result)}\n\n"
            "=== RETRIEVED EVIDENCE (0 items) ===\nNo external evidence chunks were retrieved.\n\n"
            "Remember: do not invent citations; use empty citations arrays and reflect limited evidence."
        )
    )
