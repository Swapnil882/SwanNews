"""Pluggable LLM fact-check verifier package."""

from .prompts import (
    CLAIM_STATUS_VALUES,
    FACT_CHECK_SYSTEM_PROMPT,
    VERDICT_VALUES,
    build_fact_check_user_prompt,
)
from .providers import (
    FallbackExtractiveProvider,
    GeminiProvider,
    LLMProvider,
    OllamaProvider,
    OpenAIProvider,
    get_provider,
)
from .verifier import normalize_verification_output, verify_claim

__all__ = [
    "VERDICT_VALUES",
    "CLAIM_STATUS_VALUES",
    "FACT_CHECK_SYSTEM_PROMPT",
    "build_fact_check_user_prompt",
    "LLMProvider",
    "GeminiProvider",
    "OpenAIProvider",
    "OllamaProvider",
    "FallbackExtractiveProvider",
    "get_provider",
    "normalize_verification_output",
    "verify_claim",
]
