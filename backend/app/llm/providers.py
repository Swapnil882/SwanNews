"""Unified async LLM provider implementations via httpx REST (zero extra SDKs)."""

from __future__ import annotations

import logging
import os
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from app.rag.chunker import split_sentences

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_LIAR_CREDIBLE = frozenset({"true", "mostly-true"})
_LIAR_MIXED = frozenset({"half-true"})
_LIAR_MISLEADING = frozenset({"barely-true", "false", "pants-fire", "pants on fire"})


class LLMProvider(ABC):
    """Unified async interface for structured JSON fact-check generation."""

    name: str

    @abstractmethod
    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any] | str:
        """Generate a JSON object (or JSON text) for a verification prompt."""


class GeminiProvider(LLMProvider):
    """Google Gemini REST API provider with responseMimeType=application/json."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.0-flash",
        timeout: float = 25.0,
    ) -> None:
        self.name = "gemini"
        self.api_key = api_key.strip()
        self.model = model.strip() or "gemini-2.0-flash"
        self.timeout = timeout

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
                "maxOutputTokens": 1200,
            },
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini returned no candidates")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        if not text:
            raise ValueError("Gemini returned empty response text")
        return text


class OpenAIProvider(LLMProvider):
    """OpenAI Chat Completions REST API provider with json_object response format."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        timeout: float = 25.0,
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self.name = "openai"
        self.api_key = api_key.strip()
        self.model = model.strip() or "gpt-4o-mini"
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            raise ValueError("OpenAI returned no choices")
        content = choices[0].get("message", {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("OpenAI returned empty content")
        return content.strip()


class OllamaProvider(LLMProvider):
    """Local Ollama /api/generate provider with format='json'."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "llama3.2",
        timeout: float = 35.0,
    ) -> None:
        self.name = "ollama"
        self.base_url = (base_url or "http://127.0.0.1:11434").rstrip("/")
        self.model = (model or "llama3.2").strip()
        self.timeout = timeout

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "system": system_prompt,
            "prompt": user_prompt,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.2},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = data.get("response", "")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Ollama returned empty response")
        return content.strip()


def _content_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall((text or "").lower()) if t not in ENGLISH_STOP_WORDS}


def _extract_claims(text: str, title: str | None = None, max_claims: int = 3) -> list[str]:
    claims: list[str] = []
    if title and title.strip():
        claims.append(title.strip()[:260])

    for sentence in split_sentences(text or ""):
        cleaned = sentence.strip()
        if len(cleaned) < 20:
            continue
        # Skip duplicate of title.
        if claims and cleaned.lower() == claims[0].lower():
            continue
        claims.append(cleaned[:260])
        if len(claims) >= max_claims:
            break

    if not claims and (text or "").strip():
        claims.append((text or "").strip()[:260])
    return claims[:max_claims]


class FallbackExtractiveProvider(LLMProvider):
    """Deterministic, citation-backed extractive analyzer requiring no LLM key.

    Combines calibrated text-only ML signals, live-news corroboration counts
    and similarity, and historical LIAR fact-check labels with explicit caveats.
    """

    def __init__(self, reason: str | None = None) -> None:
        self.name = "fallback_extractive"
        self.reason = reason or (
            "no generative LLM API key is configured, so this report uses deterministic "
            "extractive analysis rather than full generative synthesis."
        )

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx = context or {}
        text = str(ctx.get("text") or "")
        title = ctx.get("title")
        evidence: list[dict[str, Any]] = list(ctx.get("evidence") or [])
        ml_result: dict[str, Any] = dict(ctx.get("ml_result") or {})
        reason = ctx.get("fallback_reason") or self.reason

        # 1. Partition evidence signals.
        live_hits: list[tuple[int, dict[str, Any]]] = []
        liar_hits: list[tuple[int, dict[str, Any]]] = []
        for idx, item in enumerate(evidence, start=1):
            if item.get("corpus_type") == "live_news":
                live_hits.append((idx, item))
            else:
                liar_hits.append((idx, item))

        strong_live = [(i, e) for i, e in live_hits if float(e.get("similarity_score", 0.0)) >= 0.22]
        moderate_live = [(i, e) for i, e in live_hits if float(e.get("similarity_score", 0.0)) >= 0.12]
        distinct_live_sources = {
            str(e.get("source_name") or "").strip().lower()
            for _, e in moderate_live
            if e.get("source_name")
        }

        credible_liar: list[tuple[int, dict[str, Any]]] = []
        mixed_liar: list[tuple[int, dict[str, Any]]] = []
        misleading_liar: list[tuple[int, dict[str, Any]]] = []
        for i, e in liar_hits:
            sim = float(e.get("similarity_score", 0.0))
            if sim < 0.18:
                continue
            label = str(e.get("known_label") or "").strip().lower()
            if label in _LIAR_CREDIBLE:
                credible_liar.append((i, e))
            elif label in _LIAR_MIXED:
                mixed_liar.append((i, e))
            elif label in _LIAR_MISLEADING:
                misleading_liar.append((i, e))

        # 2. Extract ML heuristic signal.
        raw_ml_score = ml_result.get("credibility_score")
        ml_score = float(raw_ml_score) if isinstance(raw_ml_score, (int, float)) else None
        ml_label = str(ml_result.get("label") or "").strip().lower()
        ml_conf = str(ml_result.get("confidence") or "").strip().lower()

        # 3. Weighted conservative decision.
        signal_score = 0.0
        evidence_weight = 0.0

        if strong_live:
            bonus = min(0.45, 0.18 * len(distinct_live_sources))
            signal_score += bonus
            evidence_weight += 0.35
        elif moderate_live:
            signal_score += min(0.22, 0.09 * len(distinct_live_sources))
            evidence_weight += 0.2

        for _, e in credible_liar:
            w = min(0.4, float(e.get("similarity_score", 0.0)))
            signal_score += w
            evidence_weight += w
        for _, e in misleading_liar:
            w = min(0.45, float(e.get("similarity_score", 0.0)))
            signal_score -= w
            evidence_weight += w
        for _, e in mixed_liar:
            w = min(0.2, float(e.get("similarity_score", 0.0)) * 0.6)
            evidence_weight += w

        # ML heuristic contributes mildly (never overrides strong retrieved evidence).
        if ml_score is not None:
            ml_delta = (ml_score - 0.5) * 0.55  # in [-0.275, +0.275]
            signal_score += ml_delta
            evidence_weight += 0.18

        has_substantive_evidence = bool(moderate_live or credible_liar or mixed_liar or misleading_liar)

        if not has_substantive_evidence and (ml_score is None or 0.38 <= ml_score <= 0.62):
            verdict = "insufficient_evidence"
            confidence = 30
        elif misleading_liar and not strong_live and (not credible_liar or len(misleading_liar) >= len(credible_liar)):
            verdict = "likely_misleading" if signal_score <= -0.15 else "mixed_or_unverified"
            confidence = min(78, int(46 + abs(signal_score) * 55))
        elif strong_live and len(distinct_live_sources) >= 2 and not misleading_liar and signal_score >= 0.15:
            verdict = "likely_credible"
            confidence = min(78, int(52 + signal_score * 45))
        elif signal_score <= -0.22 and (misleading_liar or (ml_score is not None and ml_score < 0.35)):
            verdict = "likely_misleading"
            confidence = min(74, int(44 + abs(signal_score) * 52))
        elif signal_score >= 0.25 and has_substantive_evidence and not misleading_liar:
            verdict = "likely_credible"
            confidence = min(75, int(48 + signal_score * 42))
        elif has_substantive_evidence:
            verdict = "mixed_or_unverified"
            confidence = min(65, int(38 + evidence_weight * 30))
        else:
            verdict = "insufficient_evidence"
            confidence = 35 if ml_conf == "low" else 42

        # 4. Build citation-backed reasoning points.
        reasoning_points: list[str] = []
        if ml_score is not None:
            reasoning_points.append(
                f"The text-only ML classifier rated this wording as '{ml_label or 'unknown'}' "
                f"(credibility score {ml_score:.2f}, confidence '{ml_conf or 'unknown'}'). "
                "This reflects linguistic patterns only, not verified factual accuracy."
            )

        if moderate_live:
            live_cites = ", ".join(f"[{i}]" for i, _ in moderate_live[:4])
            top_live_sim = max(float(e.get("similarity_score", 0.0)) for _, e in moderate_live)
            reasoning_points.append(
                f"Found {len(moderate_live)} related live-news excerpt(s) across "
                f"{len(distinct_live_sources)} outlet(s) {live_cites} "
                f"(highest relevance score: {top_live_sim:.2f})."
            )
        else:
            reasoning_points.append(
                "No closely matching live-news articles were found in the current local index."
            )

        if credible_liar or mixed_liar or misleading_liar:
            parts: list[str] = []
            if credible_liar:
                cites = ", ".join(f"[{i}]" for i, _ in credible_liar[:3])
                parts.append(f"{len(credible_liar)} rated true/mostly-true {cites}")
            if mixed_liar:
                cites = ", ".join(f"[{i}]" for i, _ in mixed_liar[:2])
                parts.append(f"{len(mixed_liar)} rated half-true {cites}")
            if misleading_liar:
                cites = ", ".join(f"[{i}]" for i, _ in misleading_liar[:3])
                parts.append(f"{len(misleading_liar)} rated barely-true/false/pants-fire {cites}")
            reasoning_points.append(
                "Historical LIAR/PolitiFact records with lexical overlap include: "
                + "; ".join(parts)
                + ". Historical claims provide context, not direct proof for new events."
            )

        # 5. Map extracted claims to matching citation indices.
        key_claims: list[dict[str, Any]] = []
        for claim_text in _extract_claims(text, title=title, max_claims=3):
            claim_tokens = _content_tokens(claim_text)
            scored_cites: list[tuple[float, int, dict[str, Any]]] = []
            for idx, item in enumerate(evidence, start=1):
                ev_tokens = _content_tokens(
                    f"{item.get('source_title', '')} {item.get('snippet', '')}"
                )
                overlap = (
                    len(claim_tokens & ev_tokens) / max(1, len(claim_tokens))
                    if claim_tokens
                    else 0.0
                )
                sim = float(item.get("similarity_score", 0.0))
                if overlap >= 0.12 or sim >= 0.25:
                    scored_cites.append((0.6 * overlap + 0.4 * sim, idx, item))

            scored_cites.sort(key=lambda tup: tup[0], reverse=True)
            chosen = scored_cites[:3]
            cite_ids = sorted(idx for _, idx, _ in chosen)

            if not chosen:
                status = "insufficient_evidence"
            else:
                has_live = any(e.get("corpus_type") == "live_news" and float(e.get("similarity_score", 0.0)) >= 0.2 for _, _, e in chosen)
                neg_liar = any(str(e.get("known_label") or "").lower() in _LIAR_MISLEADING for _, _, e in chosen)
                pos_liar = any(str(e.get("known_label") or "").lower() in _LIAR_CREDIBLE for _, _, e in chosen)
                if neg_liar and not has_live and not pos_liar:
                    status = "contradicted"
                elif has_live and not neg_liar:
                    status = "supported" if len(chosen) >= 2 else "partially_supported"
                elif pos_liar and not neg_liar:
                    status = "partially_supported"
                else:
                    status = "unverified"

            key_claims.append(
                {
                    "claim": claim_text,
                    "status": status,
                    "citations": cite_ids,
                }
            )

        # 6. Compose concise neutral summary with citations.
        top_cites = ""
        cited_indices: list[int] = []
        for idx, _ in (strong_live or moderate_live)[:2]:
            cited_indices.append(idx)
        for idx, _ in (misleading_liar + credible_liar)[:2]:
            if idx not in cited_indices:
                cited_indices.append(idx)
        if cited_indices:
            top_cites = " " + " ".join(f"[{i}]" for i in sorted(cited_indices))

        summary_map = {
            "likely_credible": (
                f"Automated extractive checks found supporting alignment with available sources{top_cites}, "
                "though independent verification from primary reporting is still recommended."
            ),
            "likely_misleading": (
                f"Automated extractive checks flagged potential credibility concerns relative to retrieved records{top_cites}. "
                "Review the cited sources directly before drawing conclusions."
            ),
            "mixed_or_unverified": (
                f"Available signals are mixed or only partially corroborated by retrieved sources{top_cites}. "
                "This claim cannot be conclusively verified from the current local index."
            ),
            "insufficient_evidence": (
                "There is insufficient matching evidence in the local news and fact-check indexes "
                "to verify or refute this claim reliably."
            ),
        }

        limitations = [
            f"Extractive fallback mode: {reason}",
            "Text-only ML credibility scores measure statistical language patterns, not objective ground truth.",
        ]
        if not live_hits:
            limitations.append(
                "No live-news corroboration was retrieved; refreshing RSS channels may provide fresher context."
            )
        if liar_hits:
            limitations.append(
                "LIAR corpus entries represent historical political statements and may not directly apply to current events."
            )

        return {
            "verdict": verdict,
            "confidence": confidence,
            "summary": summary_map[verdict],
            "key_claims": key_claims,
            "reasoning_points": reasoning_points,
            "limitations": limitations,
        }


def _load_settings() -> Any | None:
    try:
        from app.core.config import settings  # type: ignore

        return settings
    except Exception:
        return None


def _resolve(explicit: str | None, attr: str, env: str, default: str = "") -> str:
    if explicit is not None:
        return explicit
    cfg = _load_settings()
    if cfg is not None:
        val = getattr(cfg, attr, None)
        if val is not None:
            return str(val)
    return os.getenv(env, default)


def get_provider(
    provider_name: str | None = None,
    gemini_key: str | None = None,
    gemini_model: str | None = None,
    openai_key: str | None = None,
    openai_model: str | None = None,
    ollama_base_url: str | None = None,
    ollama_model: str | None = None,
) -> LLMProvider:
    """Select the best configured LLMProvider, gracefully falling back if unavailable."""
    choice = _resolve(provider_name, "LLM_PROVIDER", "LLM_PROVIDER", "auto").strip().lower()
    g_key = _resolve(gemini_key, "GEMINI_API_KEY", "GEMINI_API_KEY", "").strip()
    g_model = _resolve(gemini_model, "GEMINI_MODEL", "GEMINI_MODEL", "gemini-2.0-flash").strip()
    o_key = _resolve(openai_key, "OPENAI_API_KEY", "OPENAI_API_KEY", "").strip()
    o_model = _resolve(openai_model, "OPENAI_MODEL", "OPENAI_MODEL", "gpt-4o-mini").strip()
    ol_url = _resolve(ollama_base_url, "OLLAMA_BASE_URL", "OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip()
    ol_model = _resolve(ollama_model, "OLLAMA_MODEL", "OLLAMA_MODEL", "llama3.2").strip()

    if choice in ("fallback", "fallback_extractive", "extractive", "none"):
        return FallbackExtractiveProvider(
            reason="deterministic extractive analysis was explicitly selected."
        )

    if choice == "gemini":
        if g_key:
            return GeminiProvider(api_key=g_key, model=g_model)
        logger.warning("LLM_PROVIDER=gemini requested, but GEMINI_API_KEY is missing; using extractive fallback.")
        return FallbackExtractiveProvider(
            reason="GEMINI_API_KEY is not configured."
        )

    if choice == "openai":
        if o_key:
            return OpenAIProvider(api_key=o_key, model=o_model)
        logger.warning("LLM_PROVIDER=openai requested, but OPENAI_API_KEY is missing; using extractive fallback.")
        return FallbackExtractiveProvider(
            reason="OPENAI_API_KEY is not configured."
        )

    if choice == "ollama":
        return OllamaProvider(base_url=ol_url, model=ol_model)

    # Auto mode: prefer configured cloud LLM keys, else fast deterministic fallback.
    if g_key:
        return GeminiProvider(api_key=g_key, model=g_model)
    if o_key:
        return OpenAIProvider(api_key=o_key, model=o_model)
    return FallbackExtractiveProvider(
        reason="no generative LLM API key (GEMINI_API_KEY or OPENAI_API_KEY) is configured."
    )
