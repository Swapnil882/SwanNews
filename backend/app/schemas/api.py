from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReliabilityTier = Literal["fact_check", "mainstream", "user_added"]
VerdictType = Literal[
    "likely_credible",
    "mixed_or_unverified",
    "likely_misleading",
    "insufficient_evidence",
]


def _validate_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("URL must start with http:// or https:// and include a valid host")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL must not include embedded credentials")
    return cleaned


class RAGStatsOut(BaseModel):
    total_chunks: int = 0
    liar_chunks: int = 0
    live_news_chunks: int = 0
    embedding_mode: str = "tfidf"
    last_updated_at: str | None = None


class HealthResponse(BaseModel):
    status: str = "ok"
    db_dialect: str = "sqlite"
    db_articles: int = 0
    db_channels: int = 0
    ml_model_loaded: bool = False
    rag_stats: RAGStatsOut = Field(default_factory=RAGStatsOut)
    llm_provider: str = "fallback"


class ChannelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    region: str
    category: str
    rss_url: str
    homepage_url: str | None = None
    reliability_tier: str
    enabled: bool
    last_scraped_at: datetime | None = None
    last_error: str | None = None
    article_count: int = 0
    created_at: datetime | None = None


class ChannelCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    region: str = Field(default="Global", min_length=2, max_length=60)
    category: str = Field(default="General", min_length=2, max_length=80)
    rss_url: str = Field(..., min_length=8, max_length=512)
    homepage_url: str | None = Field(default=None, max_length=512)

    @field_validator("name", "region", "category")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("rss_url")
    @classmethod
    def _check_rss_url(cls, value: str) -> str:
        validated = _validate_http_url(value)
        if not validated:
            raise ValueError("A valid RSS feed URL is required")
        return validated

    @field_validator("homepage_url")
    @classmethod
    def _check_homepage_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)


class ChannelUpdate(BaseModel):
    enabled: bool | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)
    category: str | None = Field(default=None, min_length=2, max_length=80)

    @field_validator("name", "category")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned


class ScrapeResultOut(BaseModel):
    channels_scraped: int = 0
    new_articles: int = 0
    errors: list[str] = Field(default_factory=list)


class TermWeight(BaseModel):
    term: str
    weight: float


class MLResult(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    label: str
    credibility_score: float = Field(ge=0.0, le=1.0)
    confidence: str
    model_name: str = ""
    top_positive_terms: list[TermWeight] = Field(default_factory=list)
    top_negative_terms: list[TermWeight] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    source_title: str
    source_name: str
    url: str | None = None
    corpus_type: Literal["live_news", "liar_factcheck"] | str
    published_at: str | None = None
    snippet: str
    similarity_score: float = Field(ge=0.0, le=1.0)
    known_label: str | None = None


class KeyClaim(BaseModel):
    claim: str
    status: str
    citations: list[int] = Field(default_factory=list)


class VerificationReportOut(BaseModel):
    verdict: VerdictType | str
    confidence: int = Field(ge=0, le=100)
    summary: str
    key_claims: list[KeyClaim] = Field(default_factory=list)
    reasoning_points: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provider_used: str = "fallback"
    ml_result: MLResult | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)


class ArticleSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    channel_id: int
    channel_name: str = ""
    channel_slug: str = ""
    region: str = ""
    reliability_tier: str = "mainstream"
    title: str
    url: str
    summary: str | None = None
    author: str | None = None
    image_url: str | None = None
    category: str | None = None
    published_at: datetime | None = None
    scraped_at: datetime
    ml_label: str | None = None
    ml_credibility_score: float | None = None
    ml_confidence: str | None = None
    verdict: str | None = None
    verdict_confidence: int | None = None
    analyzed_at: datetime | None = None


class ArticleDetailOut(ArticleSummaryOut):
    full_text: str | None = None
    ml_result: MLResult | None = None
    analysis: VerificationReportOut | None = None
    related_articles: list[ArticleSummaryOut] = Field(default_factory=list)


class PaginatedArticlesOut(BaseModel):
    items: list[ArticleSummaryOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 12
    pages: int = 1


class VerifyRequest(BaseModel):
    text: str | None = Field(default=None, max_length=20000)
    url: str | None = Field(default=None, max_length=2048)

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)

    @model_validator(mode="after")
    def _require_text_or_url(self) -> "VerifyRequest":
        has_text = bool(self.text and self.text.strip())
        has_url = bool(self.url and self.url.strip())
        if not has_text and not has_url:
            raise ValueError("Provide at least one non-empty 'text' or 'url' field to verify.")
        if self.text is not None:
            self.text = self.text.strip() or None
        if self.url is not None:
            self.url = self.url.strip() or None
        return self


class ModelsResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    active_model: str = ""
    model_card: dict[str, Any] = Field(default_factory=dict)
    dataset_report: dict[str, Any] = Field(default_factory=dict)
    benchmarks: list[dict[str, Any]] = Field(default_factory=list)
    metadata_benchmark: dict[str, Any] | None = None
    notes: str | list[str] | dict[str, Any] | None = None
