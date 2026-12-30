"""High-level claim verification orchestrator with defensive JSON validation."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from typing import Any

import httpx

from .prompts import (
    CLAIM_STATUS_VALUES,
    FACT_CHECK_SYSTEM_PROMPT,
    VERDICT_VALUES,
    build_fact_check_user_prompt,
)
from .providers import FallbackExtractiveProvider, get_provider

logger = logging.getLogger(__name__)

_VERDICT_SET = frozenset(VERDICT_VALUES)
_STATUS_SET = frozenset(CLAIM_STATUS_VALUES)

_VERDICT_ALIASES = {
    "credible": "likely_credible",
    "true": "likely_credible",
    "mostly_true": "likely_credible",
    "mostly-true": "likely_credible",
    "reliable": "likely_credible",
    "supported": "likely_credible",
    "misleading": "likely_misleading",
    "false": "likely_misleading",
    "fake": "likely_misleading",
    "pants_fire": "likely_misleading",
    "pants-fire": "likely_misleading",
    "barely_true": "likely_misleading",
    "barely-true": "likely_misleading",
    "contradicted": "likely_misleading",
    "mixed": "mixed_or_unverified",
    "unverified": "mixed_or_unverified",
    "half_true": "mixed_or_unverified",
    "half-true": "mixed_or_unverified",
    "partially_supported": "mixed_or_unverified",
    "uncertain": "mixed_or_unverified",
    "insufficient": "insufficient_evidence",
    "unknown": "insufficient_evidence",
    "inconclusive": "insufficient_evidence",
}

_STATUS_ALIASES = {
    "true": "supported",
    "verified": "supported",
    "corroborated": "supported",
    "likely_credible": "supported",
    "partial": "partially_supported",
    "mixed": "partially_supported",
    "false": "contradicted",
    "refuted": "contradicted",
    "debunked": "contradicted",
    "misleading": "contradicted",
    "unknown": "unverified",
    "insufficient": "insufficient_evidence",
}

_CITATION_TAG_RE = re.compile(r"\[(\d+)\]")
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)

# Short auth-error cooldown so an invalid API key doesn't stall every batch call
_AUTH_COOLDOWN_SECONDS = 300.0
_AUTH_FAIL_LOCK = threading.Lock()
_AUTH_FAILED_UNTIL: dict[str, tuple[float, str]] = {}


def _provider_cache_key(provider: Any) -> str:
    secret = str(getattr(provider, "api_key", "") or "")
    model = str(getattr(provider, "model", "") or "")
    digest = hashlib.sha256(secret.encode("utf-8")).hexdigest()[:10] if secret else "nokey"
    return f"{getattr(provider, 'name', 'unknown')}:{model}:{digest}"


def _check_auth_cooldown(key: str) -> str | None:
    now = time.monotonic()
    with _AUTH_FAIL_LOCK:
        entry = _AUTH_FAILED_UNTIL.get(key)
        if entry is None:
            return None
        expires_at, reason = entry
        if now >= expires_at:
            _AUTH_FAILED_UNTIL.pop(key, None)
            return None
        return reason


def _record_auth_failure(key: str, reason: str) -> None:
    with _AUTH_FAIL_LOCK:
        _AUTH_FAILED_UNTIL[key] = (time.monotonic() + _AUTH_COOLDOWN_SECONDS, reason)


def reset_provider_auth_cooldown() -> None:
    """Clear cached auth-failure cooldown entries (useful for tests or after key rotation)."""
    with _AUTH_FAIL_LOCK:
        _AUTH_FAILED_UNTIL.clear()


def _extract_json_object(raw: dict[str, Any] | str) -> dict[str, Any]:
    """Defensively parse JSON object from a dict, JSON string, or fenced text."""
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        raise ValueError(f"Expected dict or str from LLM provider, got {type(raw).__name__}")

    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Empty LLM response")

    # Direct parse.
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Markdown code fence extraction.
    fence_match = _CODE_FENCE_RE.search(cleaned)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1).strip())
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    # First balanced {...} substring extraction.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(cleaned[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Could not parse a valid JSON object from LLM response")


def _normalize_verdict(val: Any) -> str:
    if not isinstance(val, str):
        return "insufficient_evidence"
    key = val.strip().lower().replace(" ", "_")
    if key in _VERDICT_SET:
        return key
    return _VERDICT_ALIASES.get(key, "insufficient_evidence")


def _normalize_confidence(val: Any) -> int:
    if isinstance(val, bool) or val is None:
        return 40
    try:
        num = float(val)
    except (TypeError, ValueError):
        return 40
    if 0.0 < num < 1.0 and isinstance(val, float):
        num *= 100.0
    return int(round(max(0.0, min(100.0, num))))


def _normalize_citations(raw_cites: Any, max_index: int) -> list[int]:
    if max_index <= 0:
        return []
    if not isinstance(raw_cites, (list, tuple, set)):
        if isinstance(raw_cites, (int, str)):
            raw_cites = [raw_cites]
        else:
            return []

    valid: set[int] = set()
    for item in raw_cites:
        if isinstance(item, bool):
            continue
        if isinstance(item, int):
            idx = item
        elif isinstance(item, str):
            m = re.search(r"\d+", item)
            if not m:
                continue
            idx = int(m.group(0))
        else:
            continue
        if 1 <= idx <= max_index:
            valid.add(idx)
    return sorted(valid)


def _strip_invalid_citation_tags(text: str, max_index: int) -> str:
    def _replace(match: re.Match[str]) -> str:
        idx = int(match.group(1))
        if 1 <= idx <= max_index:
            return match.group(0)
        return ""

    cleaned = _CITATION_TAG_RE.sub(_replace, text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _normalize_evidence(evidence: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in evidence or []:
        if not isinstance(item, dict):
            continue
        score_raw = item.get("similarity_score", 0.0)
        try:
            score = max(0.0, min(1.0, float(score_raw)))
        except (TypeError, ValueError):
            score = 0.0
        corpus = str(item.get("corpus_type") or "live_news")
        if corpus not in ("live_news", "liar_factcheck"):
            corpus = "live_news"
        normalized.append(
            {
                "source_title": str(item.get("source_title") or "Untitled"),
                "source_name": str(item.get("source_name") or "Unknown Source"),
                "url": str(item["url"]) if item.get("url") else None,
                "corpus_type": corpus,
                "published_at": str(item["published_at"]) if item.get("published_at") else None,
                "snippet": str(item.get("snippet") or ""),
                "similarity_score": round(score, 4),
                "known_label": str(item["known_label"]) if item.get("known_label") else None,
            }
        )
    return normalized


def _normalize_ml_result(ml_result: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(ml_result, dict):
        return {
            "label": "unknown",
            "credibility_score": 0.5,
            "confidence": "low",
            "model_name": "unavailable",
            "top_positive_terms": [],
            "top_negative_terms": [],
        }

    score_raw = ml_result.get("credibility_score", 0.5)
    try:
        score = max(0.0, min(1.0, float(score_raw)))
    except (TypeError, ValueError):
        score = 0.5

    def _clean_terms(raw_terms: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for t in raw_terms or []:
            if isinstance(t, dict) and t.get("term"):
                try:
                    weight = float(t.get("weight", 0.0))
                except (TypeError, ValueError):
                    weight = 0.0
                out.append({"term": str(t["term"]), "weight": round(weight, 4)})
        return out

    return {
        "label": str(ml_result.get("label") or "unknown"),
        "credibility_score": round(score, 4),
        "confidence": str(ml_result.get("confidence") or "low"),
        "model_name": str(ml_result.get("model_name") or "text-only"),
        "top_positive_terms": _clean_terms(ml_result.get("top_positive_terms")),
        "top_negative_terms": _clean_terms(ml_result.get("top_negative_terms")),
    }


def normalize_verification_output(
    raw: dict[str, Any] | str,
    evidence: list[dict[str, Any]] | None = None,
    ml_result: dict[str, Any] | None = None,
    provider_used: str = "fallback_extractive",
    extra_limitations: list[str] | None = None,
) -> dict[str, Any]:
    """Validate and normalize raw LLM output into the exact VerificationReport schema."""
    parsed = _extract_json_object(raw)
    norm_evidence = _normalize_evidence(evidence)
    norm_ml = _normalize_ml_result(ml_result)
    max_cite = len(norm_evidence)

    verdict = _normalize_verdict(parsed.get("verdict"))
    confidence = _normalize_confidence(parsed.get("confidence"))

    raw_summary = parsed.get("summary")
    summary = (
        _strip_invalid_citation_tags(str(raw_summary).strip(), max_cite)
        if raw_summary
        else "Verification summary was unavailable."
    )

    key_claims: list[dict[str, Any]] = []
    raw_claims = parsed.get("key_claims")
    if isinstance(raw_claims, list):
        for item in raw_claims[:8]:
            if isinstance(item, str):
                claim_text = item.strip()
                if claim_text:
                    key_claims.append(
                        {"claim": claim_text, "status": "unverified", "citations": []}
                    )
                continue
            if not isinstance(item, dict):
                continue
            claim_text = str(item.get("claim") or "").strip()
            if not claim_text:
                continue
            raw_status = str(item.get("status") or "unverified").strip().lower().replace(" ", "_")
            status = raw_status if raw_status in _STATUS_SET else _STATUS_ALIASES.get(raw_status, "unverified")
            citations = _normalize_citations(item.get("citations"), max_cite)
            key_claims.append(
                {
                    "claim": _strip_invalid_citation_tags(claim_text, max_cite),
                    "status": status,
                    "citations": citations,
                }
            )

    reasoning_points: list[str] = []
    raw_reasoning = parsed.get("reasoning_points")
    if isinstance(raw_reasoning, list):
        for point in raw_reasoning[:10]:
            s = _strip_invalid_citation_tags(str(point).strip(), max_cite)
            if s:
                reasoning_points.append(s)

    limitations: list[str] = []
    raw_limitations = parsed.get("limitations")
    if isinstance(raw_limitations, list):
        for lim in raw_limitations[:8]:
            s = str(lim).strip()
            if s and s not in limitations:
                limitations.append(s)

    for extra in extra_limitations or []:
        if extra and extra not in limitations:
            limitations.append(extra)

    # Guarantee explicit epistemic humility caveat on text-only ML scoring.
    if not any("ml" in lim.lower() or "ground truth" in lim.lower() or "heuristic" in lim.lower() for lim in limitations):
        limitations.append(
            "Text-only ML credibility scores are statistical heuristics and do not establish ground truth."
        )

    return {
        "verdict": verdict,
        "confidence": confidence,
        "summary": summary,
        "key_claims": key_claims,
        "reasoning_points": reasoning_points,
        "limitations": limitations,
        "provider_used": provider_used,
        "ml_result": norm_ml,
        "evidence": norm_evidence,
    }


async def verify_claim(
    text: str,
    title: str | None = None,
    source_url: str | None = None,
    source_name: str | None = None,
    evidence: list[dict[str, Any]] | None = None,
    ml_result: dict[str, Any] | None = None,
    provider_override: str | None = None,
) -> dict[str, Any]:
    """Verify a claim or article using the configured LLM provider with safe fallback.

    Always returns a validated VerificationReport dictionary with clamped
    confidence, valid verdict enum, validated citation indices, normalized
    ML result, and retrieved evidence.
    """
    norm_evidence = _normalize_evidence(evidence)
    norm_ml = _normalize_ml_result(ml_result)
    context: dict[str, Any] = {
        "text": text or "",
        "title": title,
        "source_url": source_url,
        "source_name": source_name,
        "evidence": norm_evidence,
        "ml_result": norm_ml,
    }

    user_prompt = build_fact_check_user_prompt(
        text=text or "",
        title=title,
        source_url=source_url,
        source_name=source_name,
        evidence=norm_evidence,
        ml_result=norm_ml,
    )

    provider = get_provider(provider_name=provider_override)
    cache_key = _provider_cache_key(provider)
    cached_auth_reason = _check_auth_cooldown(cache_key)
    if cached_auth_reason is not None:
        fallback = FallbackExtractiveProvider(reason=cached_auth_reason)
        context["fallback_reason"] = fallback.reason
        raw_fallback = await fallback.generate_json(
            system_prompt=FACT_CHECK_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            context=context,
        )
        return normalize_verification_output(
            raw=raw_fallback,
            evidence=norm_evidence,
            ml_result=norm_ml,
            provider_used=fallback.name,
        )

    try:
        raw_response = await provider.generate_json(
            system_prompt=FACT_CHECK_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            context=context,
        )
        return normalize_verification_output(
            raw=raw_response,
            evidence=norm_evidence,
            ml_result=norm_ml,
            provider_used=provider.name,
        )
    except Exception as exc:
        status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        if status_code in (401, 403):
            reason = (
                f"primary provider '{provider.name}' rejected credentials "
                f"(HTTP {status_code}); check backend/.env."
            )
            _record_auth_failure(cache_key, reason)
            logger.warning("%s Caching fallback cooldown for %ds.", reason, int(_AUTH_COOLDOWN_SECONDS))
        else:
            reason = f"primary provider '{provider.name}' failed ({type(exc).__name__})."
            logger.warning(
                "LLM provider %r failed (%s); falling back to deterministic extractive verifier.",
                provider.name,
                exc,
            )
        fallback = FallbackExtractiveProvider(reason=reason)
        context["fallback_reason"] = fallback.reason
        raw_fallback = await fallback.generate_json(
            system_prompt=FACT_CHECK_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            context=context,
        )
        return normalize_verification_output(
            raw=raw_fallback,
            evidence=norm_evidence,
            ml_result=norm_ml,
            provider_used=fallback.name,
        )
