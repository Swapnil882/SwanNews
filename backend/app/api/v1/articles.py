from __future__ import annotations

import json
import logging
import math
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.db import get_db, utc_now
from app.llm.verifier import verify_claim
from app.ml.predictor import predict_text
from app.models.orm import Article, Channel
from app.rag.retriever import retrieve
from app.scraper.image_check import inspect_image_url_heuristics
from app.scraper.service import build_prediction_text
from app.schemas import (
    ArticleDetailOut,
    ArticleSummaryOut,
    MLResult,
    PaginatedArticlesOut,
    TermWeight,
    VerificationReportOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/articles", tags=["articles"])


def _parse_terms(raw_json: str | None) -> tuple[str, list[TermWeight], list[TermWeight]]:
    if not raw_json:
        return "", [], []
    try:
        data = json.loads(raw_json)
        if not isinstance(data, dict):
            return "", [], []
    except Exception:
        return "", [], []

    def _to_weights(items: Any) -> list[TermWeight]:
        out: list[TermWeight] = []
        if not isinstance(items, list):
            return out
        for entry in items:
            if isinstance(entry, dict) and entry.get("term"):
                try:
                    out.append(TermWeight(term=str(entry["term"]), weight=float(entry.get("weight", 0.0))))
                except Exception:
                    continue
        return out

    return (
        str(data.get("model_name") or ""),
        _to_weights(data.get("top_positive_terms")),
        _to_weights(data.get("top_negative_terms")),
    )


def _parse_ml_result(article: Article) -> MLResult | None:
    if article.ml_label is None or article.ml_credibility_score is None:
        return None
    model_name, pos_terms, neg_terms = _parse_terms(article.ml_terms_json)
    score = max(0.0, min(1.0, float(article.ml_credibility_score)))
    return MLResult(
        label=article.ml_label,
        credibility_score=score,
        confidence=article.ml_confidence or "low",
        model_name=model_name,
        top_positive_terms=pos_terms,
        top_negative_terms=neg_terms,
    )


def _parse_analysis(article: Article) -> VerificationReportOut | None:
    if not article.analysis_json:
        return None
    try:
        data = json.loads(article.analysis_json)
        return VerificationReportOut.model_validate(data)
    except Exception as exc:
        logger.warning("Failed to parse saved analysis_json for article %s: %s", article.id, exc)
        return None


def _article_to_summary(article: Article) -> ArticleSummaryOut:
    ch = article.channel
    return ArticleSummaryOut(
        id=article.id,
        channel_id=article.channel_id,
        channel_name=ch.name if ch else "",
        channel_slug=ch.slug if ch else "",
        region=ch.region if ch else "",
        reliability_tier=ch.reliability_tier if ch else "mainstream",
        title=article.title,
        url=article.url,
        summary=article.summary,
        author=article.author,
        image_url=article.image_url,
        category=article.category,
        published_at=article.published_at,
        scraped_at=article.scraped_at,
        ml_label=article.ml_label,
        ml_credibility_score=article.ml_credibility_score,
        ml_confidence=article.ml_confidence,
        verdict=article.verdict,
        verdict_confidence=article.verdict_confidence,
        analyzed_at=article.analyzed_at,
    )


def _find_related_articles(db: Session, article: Article, limit: int = 4) -> list[ArticleSummaryOut]:
    query = f"{article.title} {article.summary or ''}".strip()
    related: list[Article] = []
    seen_ids: set[int] = {article.id}

    if query:
        try:
            hits = retrieve(
                query=query,
                top_k=limit + 4,
                exclude_url=article.url,
                corpus_filter="live_news",
            )
            urls = [str(h["url"]) for h in hits if h.get("url")]
            if urls:
                rows = list(
                    db.scalars(
                        select(Article)
                        .options(joinedload(Article.channel))
                        .where(Article.url.in_(urls), Article.id != article.id)
                    ).all()
                )
                by_url = {r.url: r for r in rows}
                for u in urls:
                    candidate = by_url.get(u)
                    if candidate is not None and candidate.id not in seen_ids:
                        related.append(candidate)
                        seen_ids.add(candidate.id)
                        if len(related) >= limit:
                            break
        except Exception as exc:
            logger.debug("RAG related-articles lookup skipped for article %s: %s", article.id, exc)

    if len(related) < limit:
        fallback_rows = list(
            db.scalars(
                select(Article)
                .options(joinedload(Article.channel))
                .where(
                    Article.channel_id == article.channel_id,
                    Article.id.notin_(list(seen_ids)),
                )
                .order_by(Article.published_at.desc(), Article.scraped_at.desc())
                .limit(limit - len(related))
            ).all()
        )
        related.extend(fallback_rows)

    return [_article_to_summary(r) for r in related[:limit]]


def _article_to_detail(db: Session, article: Article) -> ArticleDetailOut:
    summary_data = _article_to_summary(article).model_dump()
    return ArticleDetailOut(
        **summary_data,
        full_text=article.full_text,
        ml_result=_parse_ml_result(article),
        analysis=_parse_analysis(article),
        related_articles=_find_related_articles(db, article),
    )


@router.get("", response_model=PaginatedArticlesOut)
def list_articles(
    channel: str | None = Query(default=None, description="Filter by channel slug or numeric ID"),
    region: str | None = Query(default=None),
    verdict: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    sort: Literal["newest", "oldest", "credibility_desc", "credibility_asc"] = Query(
        default="newest"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedArticlesOut:
    """List paginated news articles with filtering, search, and sorting."""
    filters = []
    joined_channel = False

    if channel is not None and channel.strip():
        ch_val = channel.strip()
        if ch_val.isdigit():
            filters.append(Article.channel_id == int(ch_val))
        else:
            joined_channel = True
            filters.append(func.lower(Channel.slug) == ch_val.lower())

    if region is not None and region.strip():
        joined_channel = True
        filters.append(func.lower(Channel.region) == region.strip().lower())

    if verdict is not None and verdict.strip():
        v_val = verdict.strip().lower()
        if v_val == "unanalyzed":
            filters.append(Article.verdict.is_(None))
        else:
            filters.append(func.lower(Article.verdict) == v_val)

    if q is not None and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Article.title.ilike(pattern),
                Article.summary.ilike(pattern),
                Article.full_text.ilike(pattern),
            )
        )

    count_stmt = select(func.count(Article.id))
    data_stmt = select(Article).options(joinedload(Article.channel))
    if joined_channel:
        count_stmt = count_stmt.join(Channel, Article.channel_id == Channel.id)
        data_stmt = data_stmt.join(Channel, Article.channel_id == Channel.id)

    for cond in filters:
        count_stmt = count_stmt.where(cond)
        data_stmt = data_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    pages = max(1, math.ceil(total / page_size))

    null_pub_last = case((Article.published_at.is_(None), 1), else_=0)
    null_score_last = case((Article.ml_credibility_score.is_(None), 1), else_=0)

    if sort == "oldest":
        data_stmt = data_stmt.order_by(null_pub_last, Article.published_at.asc(), Article.id.asc())
    elif sort == "credibility_desc":
        data_stmt = data_stmt.order_by(
            null_score_last, Article.ml_credibility_score.desc(), Article.id.desc()
        )
    elif sort == "credibility_asc":
        data_stmt = data_stmt.order_by(
            null_score_last, Article.ml_credibility_score.asc(), Article.id.desc()
        )
    else:  # newest
        data_stmt = data_stmt.order_by(
            null_pub_last, Article.published_at.desc(), Article.scraped_at.desc(), Article.id.desc()
        )

    offset = (page - 1) * page_size
    articles = list(db.scalars(data_stmt.offset(offset).limit(page_size)).all())

    return PaginatedArticlesOut(
        items=[_article_to_summary(a) for a in articles],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


async def _run_article_analysis(db: Session, article: Article) -> VerificationReportOut:
    """Run consistent ML scoring, RAG retrieval, and LLM/fallback verification for one article."""
    body_text = (article.full_text or article.summary or "").strip()
    combined_text = f"{article.title}\n\n{body_text}".strip() if body_text else article.title
    ml_input = build_prediction_text(article.title, article.summary, article.full_text)

    ml_raw = predict_text(ml_input)

    try:
        evidence = retrieve(
            query=f"{article.title}. {body_text[:600]}".strip(),
            top_k=6,
            exclude_url=article.url,
        )
    except Exception as exc:
        logger.warning("RAG retrieval failed during article %s analysis: %s", article.id, exc)
        evidence = []

    report_raw = await verify_claim(
        text=combined_text,
        title=article.title,
        source_url=article.url,
        source_name=article.channel.name if article.channel else None,
        evidence=evidence,
        ml_result=ml_raw,
    )
    report = VerificationReportOut.model_validate(report_raw)
    img_check = inspect_image_url_heuristics(article.image_url)
    for note in img_check.get("notes", []):
        if note not in report.limitations:
            report.limitations.append(note)

    article.ml_label = ml_raw.get("label")
    article.ml_credibility_score = (
        float(ml_raw["credibility_score"]) if ml_raw.get("credibility_score") is not None else None
    )
    article.ml_confidence = ml_raw.get("confidence")
    article.ml_terms_json = json.dumps(
        {
            "model_name": ml_raw.get("model_name", ""),
            "top_positive_terms": ml_raw.get("top_positive_terms", []),
            "top_negative_terms": ml_raw.get("top_negative_terms", []),
        }
    )
    article.verdict = str(report.verdict)
    article.verdict_confidence = int(report.confidence)
    article.analysis_json = report.model_dump_json()
    article.analyzed_at = utc_now()
    return report


@router.post("/analyze-pending")
async def analyze_pending_articles(
    limit: int = Query(default=25, ge=1, le=200),
    channel: str | None = Query(default=None, description="Optional channel slug or ID"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Batch-verify unanalyzed scraped articles (ML + RAG + LLM/fallback)."""
    stmt = (
        select(Article)
        .options(joinedload(Article.channel))
        .where(Article.verdict.is_(None))
    )
    if channel is not None and channel.strip():
        ch_val = channel.strip()
        if ch_val.isdigit():
            stmt = stmt.where(Article.channel_id == int(ch_val))
        else:
            stmt = stmt.join(Channel, Article.channel_id == Channel.id).where(
                func.lower(Channel.slug) == ch_val.lower()
            )
    rows = list(
        db.scalars(
            stmt.order_by(Article.published_at.desc(), Article.scraped_at.desc()).limit(limit)
        ).all()
    )

    analyzed = 0
    verdict_counts: dict[str, int] = {}
    for article in rows:
        report = await _run_article_analysis(db, article)
        verdict_counts[str(report.verdict)] = verdict_counts.get(str(report.verdict), 0) + 1
        analyzed += 1

    if analyzed:
        db.commit()

    remaining = int(
        db.scalar(select(func.count(Article.id)).where(Article.verdict.is_(None))) or 0
    )
    return {
        "analyzed": analyzed,
        "remaining_unanalyzed": remaining,
        "verdicts": verdict_counts,
    }


@router.get("/{article_id}", response_model=ArticleDetailOut)
def get_article(article_id: int, db: Session = Depends(get_db)) -> ArticleDetailOut:
    """Fetch a single article with full text, ML breakdown, saved analysis, and related stories."""
    article = db.scalar(
        select(Article).options(joinedload(Article.channel)).where(Article.id == article_id)
    )
    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")
    return _article_to_detail(db, article)


@router.post("/{article_id}/analyze", response_model=ArticleDetailOut)
async def analyze_article(article_id: int, db: Session = Depends(get_db)) -> ArticleDetailOut:
    """Run ML scoring, RAG evidence retrieval, and LLM verification for a stored article."""
    article = db.scalar(
        select(Article).options(joinedload(Article.channel)).where(Article.id == article_id)
    )
    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")

    await _run_article_analysis(db, article)
    db.commit()
    db.refresh(article)
    return _article_to_detail(db, article)
