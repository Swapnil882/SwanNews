from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UTCDateTime, utc_now


class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)
    region: Mapped[str] = mapped_column(String(60), nullable=False, default="Global", index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="General")
    rss_url: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    homepage_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    reliability_tier: Mapped[str] = mapped_column(
        String(32), nullable=False, default="user_added"
    )  # fact_check | mainstream | user_added
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    last_scraped_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    articles: Mapped[list["Article"]] = relationship(
        back_populates="channel", cascade="all, delete-orphan"
    )


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[int] = mapped_column(
        ForeignKey("channels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    normalized_title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, index=True)
    scraped_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )

    # Calibrated ML scoring fields
    ml_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ml_credibility_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ml_confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ml_terms_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Deep RAG + LLM verification fields
    verdict: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    verdict_confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    analysis_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    channel: Mapped["Channel"] = relationship(back_populates="articles")


class VerificationReport(Base):
    __tablename__ = "verification_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    input_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    input_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ml_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ml_credibility_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    verdict: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    confidence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provider_used: Mapped[str] = mapped_column(String(80), nullable=False, default="fallback")
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )
