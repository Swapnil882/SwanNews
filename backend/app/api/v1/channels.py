from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.ml.predictor import predict_text
from app.models.orm import Article, Channel
from app.rag.retriever import index_articles
from app.schemas import ChannelCreate, ChannelOut, ChannelUpdate, ScrapeResultOut
from app.scraper.channels import slugify_channel
from app.scraper.fetcher import SSRFError, validate_url_or_raise
from app.scraper.service import scrape_all_channels_async, scrape_channel_async

router = APIRouter(prefix="/channels", tags=["channels"])


def _channel_to_out(channel: Channel, article_count: int = 0) -> ChannelOut:
    return ChannelOut(
        id=channel.id,
        name=channel.name,
        slug=channel.slug,
        region=channel.region,
        category=channel.category,
        rss_url=channel.rss_url,
        homepage_url=channel.homepage_url,
        reliability_tier=channel.reliability_tier,
        enabled=channel.enabled,
        last_scraped_at=channel.last_scraped_at,
        last_error=channel.last_error,
        article_count=int(article_count),
        created_at=channel.created_at,
    )


def _article_counts_by_channel(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(Article.channel_id, func.count(Article.id)).group_by(Article.channel_id)
    ).all()
    return {int(cid): int(cnt) for cid, cnt in rows}


@router.get("", response_model=list[ChannelOut])
def list_channels(db: Session = Depends(get_db)) -> list[ChannelOut]:
    """List all configured news channels with live article counts."""
    channels = list(db.scalars(select(Channel).order_by(Channel.region, Channel.name)).all())
    counts = _article_counts_by_channel(db)
    return [_channel_to_out(ch, counts.get(ch.id, 0)) for ch in channels]


@router.post("", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def create_channel(payload: ChannelCreate, db: Session = Depends(get_db)) -> ChannelOut:
    """Add a new RSS news channel after SSRF validation and uniqueness checks."""
    try:
        validated_rss = validate_url_or_raise(payload.rss_url)
    except SSRFError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"RSS URL failed safety validation: {exc}",
        ) from exc

    validated_homepage: str | None = None
    if payload.homepage_url:
        try:
            validated_homepage = validate_url_or_raise(payload.homepage_url)
        except SSRFError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Homepage URL failed safety validation: {exc}",
            ) from exc

    slug = slugify_channel(payload.name)
    existing = db.scalar(
        select(Channel).where(or_(Channel.slug == slug, Channel.rss_url == validated_rss))
    )
    if existing is not None:
        detail = (
            "A channel with this RSS URL already exists."
            if existing.rss_url == validated_rss
            else "A channel with this name/slug already exists."
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

    channel = Channel(
        name=payload.name,
        slug=slug,
        region=payload.region,
        category=payload.category,
        rss_url=validated_rss,
        homepage_url=validated_homepage,
        reliability_tier="user_added",
        enabled=True,
    )
    db.add(channel)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Channel with the same slug or RSS URL already exists.",
        ) from exc

    db.refresh(channel)
    return _channel_to_out(channel, article_count=0)


@router.patch("/{channel_id}", response_model=ChannelOut)
def update_channel(
    channel_id: int,
    payload: ChannelUpdate,
    db: Session = Depends(get_db),
) -> ChannelOut:
    """Update a channel's enabled state, display name, or category."""
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")

    if payload.enabled is not None:
        channel.enabled = payload.enabled
    if payload.name is not None:
        channel.name = payload.name
    if payload.category is not None:
        channel.category = payload.category

    db.commit()
    db.refresh(channel)
    article_count = int(
        db.scalar(select(func.count(Article.id)).where(Article.channel_id == channel.id)) or 0
    )
    return _channel_to_out(channel, article_count=article_count)


@router.post("/scrape", response_model=ScrapeResultOut)
async def scrape_channels(
    channel_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
) -> ScrapeResultOut:
    """Trigger scraping for one channel or all enabled channels, scoring and indexing new articles."""
    if channel_id is not None:
        channel = db.get(Channel, channel_id)
        if channel is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")
        res = await scrape_channel_async(
            db,
            channel,
            predictor_fn=predict_text,
            on_new_articles=index_articles,
        )
        errors = [f"{res['channel_name']}: {res['error']}"] if res.get("error") else []
        return ScrapeResultOut(
            channels_scraped=1,
            new_articles=int(res.get("new_articles", 0)),
            errors=errors,
        )

    res = await scrape_all_channels_async(
        db,
        predictor_fn=predict_text,
        on_new_articles=index_articles,
    )
    return ScrapeResultOut(
        channels_scraped=int(res.get("channels_scraped", 0)),
        new_articles=int(res.get("new_articles", 0)),
        errors=list(res.get("errors", [])),
    )
