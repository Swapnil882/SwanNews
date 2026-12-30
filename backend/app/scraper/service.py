from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utc_now
from app.models.orm import Article, Channel
from app.scraper.fetcher import FetchError, SSRFError, fetch_url
from app.scraper.parser import extract_article_text, parse_feed

logger = logging.getLogger(__name__)

_TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "ref_", "igshid")
_TRACKING_PARAMS = {"ref", "source", "rss", "oc", "smid", "spm"}
_NORM_TITLE_RE = re.compile(r"[^a-z0-9\s]+")
_WS_RE = re.compile(r"\s+")

PredictorFn = Callable[[str], dict[str, Any]]
OnNewArticlesHook = Callable[[list[dict[str, Any]]], Any]


def normalize_url(url: str) -> str:
    """Strip fragments and common tracking query parameters for deduplication."""
    cleaned = (url or "").strip()
    parsed = urlsplit(cleaned)
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith(_TRACKING_PARAM_PREFIXES) and k.lower() not in _TRACKING_PARAMS
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit(
        (
            parsed.scheme.lower(),
            (parsed.hostname or "").lower()
            + (f":{parsed.port}" if parsed.port and parsed.port not in {80, 443} else ""),
            path,
            urlencode(sorted(query_pairs)),
            "",
        )
    )


def hash_url(url: str) -> str:
    """Return a SHA-256 hex digest of the normalized URL."""
    return hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()


def normalize_title(title: str) -> str:
    """Normalize a headline for case/punctuation-insensitive deduplication."""
    lowered = _NORM_TITLE_RE.sub(" ", (title or "").lower())
    return _WS_RE.sub(" ", lowered).strip()[:500]


def build_prediction_text(
    title: str,
    summary: str | None = None,
    full_text: str | None = None,
    *,
    max_body_chars: int = 1200,
) -> str:
    """Build a consistent ML scoring string across scrape-time and analyze-time.

    The text-only ML model is trained on concise statements (LIAR dataset), so we
    combine the headline with the lead summary or opening excerpt (capped at
    `max_body_chars`) so scrape-time and deep-analysis ML scores stay aligned.
    """
    clean_title = (title or "").strip()
    clean_summary = (summary or "").strip()
    clean_body = (full_text or "").strip()

    lead = clean_body if len(clean_body) > len(clean_summary) else clean_summary
    if not lead:
        return clean_title
    excerpt = lead[:max_body_chars].strip()
    if clean_title and excerpt.lower().startswith(clean_title.lower()):
        return excerpt
    return f"{clean_title}. {excerpt}".strip() if clean_title else excerpt


def _run_coro_sync(coro: Any) -> Any:
    """Run an async coroutine safely whether or not an event loop is already running."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _decode_bytes(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("latin-1", errors="ignore")


async def fetch_and_extract_url_async(url: str) -> dict[str, Any]:
    """Fetch a single URL safely and extract its article text and metadata."""
    body, final_url, content_type = await fetch_url(
        url,
        accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    )
    if content_type and not any(
        allowed in content_type.lower()
        for allowed in ("text/html", "application/xhtml", "text/plain", "xml")
    ):
        raise FetchError(f"Unsupported content type for article extraction: {content_type}")

    html = _decode_bytes(body)
    extracted = extract_article_text(html, final_url)
    return {
        "url": final_url,
        "title": extracted.get("title") or "",
        "text": extracted.get("text") or extracted.get("summary") or "",
        "summary": extracted.get("summary"),
        "author": extracted.get("author"),
        "published_at": extracted.get("published_at"),
        "image_url": extracted.get("image_url"),
        "source_name": extracted.get("source_name") or "",
    }


def fetch_and_extract_url(url: str) -> dict[str, Any]:
    """Synchronous wrapper around `fetch_and_extract_url_async`."""
    return _run_coro_sync(fetch_and_extract_url_async(url))


async def _fetch_feed_and_articles(
    rss_url: str, max_items: int, fetch_full: bool
) -> list[dict[str, Any]]:
    body, final_feed_url, _content_type = await fetch_url(rss_url)
    entries = parse_feed(body, final_feed_url)[:max_items]

    if not fetch_full or not entries:
        return entries

    sem = asyncio.Semaphore(4)

    async def _enrich(entry: dict[str, Any]) -> dict[str, Any]:
        enriched = dict(entry)
        article_url = entry.get("url")
        if not article_url:
            return enriched
        async with sem:
            try:
                art_body, final_url, ctype = await fetch_url(
                    article_url,
                    timeout=8.0,
                    accept="text/html,application/xhtml+xml,*/*;q=0.8",
                )
                if ctype and "html" not in ctype.lower() and "text" not in ctype.lower():
                    return enriched
                extracted = extract_article_text(_decode_bytes(art_body), final_url)
                existing_len = max(
                    len(enriched.get("full_text") or ""),
                    len(enriched.get("summary") or ""),
                )
                if extracted.get("text") and len(extracted["text"]) > existing_len:
                    enriched["full_text"] = extracted["text"]
                if not enriched.get("summary") and extracted.get("summary"):
                    enriched["summary"] = extracted["summary"]
                if not enriched.get("author") and extracted.get("author"):
                    enriched["author"] = extracted["author"]
                if not enriched.get("image_url") and extracted.get("image_url"):
                    enriched["image_url"] = extracted["image_url"]
                if not enriched.get("published_at") and extracted.get("published_at"):
                    enriched["published_at"] = extracted["published_at"]
            except (SSRFError, FetchError) as exc:
                logger.debug("Skipping full-text fetch for %s: %s", article_url, exc)
            except Exception as exc:
                logger.debug("Unexpected error fetching %s: %s", article_url, exc)
        return enriched

    return list(await asyncio.gather(*[_enrich(e) for e in entries]))


def _persist_channel_entries(
    db: Session,
    channel: Channel,
    entries: list[dict[str, Any]],
    predictor_fn: PredictorFn | None = None,
    on_new_articles: OnNewArticlesHook | None = None,
    *,
    _collected_payload: list[dict[str, Any]] | None = None,
) -> tuple[int, int]:
    """Deduplicate, optionally ML-score, save new articles, and notify RAG hook."""
    candidate_hashes = [hash_url(e["url"]) for e in entries if e.get("url")]
    candidate_urls = [e["url"] for e in entries if e.get("url")]
    candidate_titles = [normalize_title(e["title"]) for e in entries if e.get("title")]

    existing_hashes: set[str] = set()
    existing_urls: set[str] = set()
    existing_titles: set[str] = set()

    if candidate_hashes:
        existing_hashes = set(
            db.scalars(select(Article.url_hash).where(Article.url_hash.in_(candidate_hashes))).all()
        )
    if candidate_urls:
        existing_urls = set(
            db.scalars(select(Article.url).where(Article.url.in_(candidate_urls))).all()
        )
    if candidate_titles:
        existing_titles = set(
            db.scalars(
                select(Article.normalized_title).where(
                    Article.normalized_title.in_(candidate_titles)
                )
            ).all()
        )

    new_models: list[Article] = []
    skipped = 0

    for entry in entries:
        raw_url = (entry.get("url") or "").strip()
        raw_title = (entry.get("title") or "").strip()
        if not raw_url or not raw_title:
            skipped += 1
            continue

        canonical_url = normalize_url(raw_url)
        u_hash = hash_url(canonical_url)
        n_title = normalize_title(raw_title)
        if (
            not n_title
            or u_hash in existing_hashes
            or raw_url in existing_urls
            or canonical_url in existing_urls
            or n_title in existing_titles
        ):
            skipped += 1
            continue

        existing_hashes.add(u_hash)
        existing_urls.add(raw_url)
        existing_urls.add(canonical_url)
        existing_titles.add(n_title)

        summary = entry.get("summary")
        full_text = entry.get("full_text") or summary or ""

        ml_label: str | None = None
        ml_score: float | None = None
        ml_confidence: str | None = None
        ml_terms_json: str | None = None

        if predictor_fn is not None:
            score_input = build_prediction_text(raw_title, summary, full_text)
            try:
                pred = predictor_fn(score_input)
                if isinstance(pred, dict):
                    ml_label = pred.get("label")
                    score_val = pred.get("credibility_score")
                    ml_score = float(score_val) if score_val is not None else None
                    ml_confidence = pred.get("confidence")
                    ml_terms_json = json.dumps(
                        {
                            "model_name": pred.get("model_name", ""),
                            "top_positive_terms": pred.get("top_positive_terms", []),
                            "top_negative_terms": pred.get("top_negative_terms", []),
                        }
                    )
            except Exception as exc:
                logger.warning("ML predictor failed for '%s': %s", raw_title[:60], exc)

        article = Article(
            channel_id=channel.id,
            title=raw_title[:500],
            url=canonical_url[:1024],
            url_hash=u_hash,
            normalized_title=n_title,
            summary=summary,
            full_text=full_text or None,
            author=(entry.get("author") or None),
            image_url=(entry.get("image_url") or None),
            category=(entry.get("category") or channel.category),
            published_at=entry.get("published_at"),
            scraped_at=utc_now(),
            ml_label=ml_label,
            ml_credibility_score=ml_score,
            ml_confidence=ml_confidence,
            ml_terms_json=ml_terms_json,
        )
        db.add(article)
        new_models.append(article)

    channel.last_scraped_at = utc_now()
    channel.last_error = None
    db.commit()

    if new_models and (on_new_articles is not None or _collected_payload is not None):
        hook_payload: list[dict[str, Any]] = []
        for art in new_models:
            db.refresh(art)
            hook_payload.append(
                {
                    "id": art.id,
                    "title": art.title,
                    "url": art.url,
                    "summary": art.summary,
                    "full_text": art.full_text,
                    "source_name": channel.name,
                    "channel_name": channel.name,
                    "region": channel.region,
                    "category": art.category,
                    "published_at": art.published_at.isoformat() if art.published_at else None,
                    "reliability_tier": channel.reliability_tier,
                }
            )
        if _collected_payload is not None:
            _collected_payload.extend(hook_payload)
        if on_new_articles is not None:
            try:
                on_new_articles(hook_payload)
            except Exception as exc:
                logger.warning("on_new_articles hook failed for channel '%s': %s", channel.name, exc)

    return len(new_models), skipped


async def scrape_channel_async(
    db: Session,
    channel: Channel,
    predictor_fn: PredictorFn | None = None,
    on_new_articles: OnNewArticlesHook | None = None,
    *,
    _collected_payload: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Fetch, deduplicate, optionally ML-score, and persist articles for one channel."""
    try:
        entries = await _fetch_feed_and_articles(
            channel.rss_url,
            max_items=settings.MAX_ARTICLES_PER_CHANNEL,
            fetch_full=settings.FETCH_FULL_ARTICLE,
        )
        new_count, skipped = _persist_channel_entries(
            db,
            channel,
            entries,
            predictor_fn=predictor_fn,
            on_new_articles=on_new_articles,
            _collected_payload=_collected_payload,
        )
        return {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "new_articles": new_count,
            "skipped": skipped,
            "error": None,
        }
    except Exception as exc:
        err_msg = str(exc)
        db.rollback()
        channel.last_error = err_msg[:1000]
        channel.last_scraped_at = utc_now()
        try:
            db.commit()
        except Exception:
            db.rollback()
        logger.warning("Failed scraping channel '%s': %s", channel.name, err_msg)
        return {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "new_articles": 0,
            "skipped": 0,
            "error": err_msg,
        }


def scrape_channel(
    db: Session,
    channel: Channel,
    predictor_fn: PredictorFn | None = None,
    on_new_articles: OnNewArticlesHook | None = None,
) -> dict[str, Any]:
    """Synchronous wrapper around `scrape_channel_async`."""
    return _run_coro_sync(
        scrape_channel_async(
            db, channel, predictor_fn=predictor_fn, on_new_articles=on_new_articles
        )
    )


async def scrape_all_channels_async(
    db: Session,
    predictor_fn: PredictorFn | None = None,
    on_new_articles: OnNewArticlesHook | None = None,
) -> dict[str, Any]:
    """Scrape all enabled channels sequentially and invoke `on_new_articles` once in a batch."""
    channels = list(
        db.scalars(select(Channel).where(Channel.enabled.is_(True)).order_by(Channel.id)).all()
    )
    total_new = 0
    errors: list[str] = []
    batched_articles: list[dict[str, Any]] = []

    for channel in channels:
        result = await scrape_channel_async(
            db,
            channel,
            predictor_fn=predictor_fn,
            on_new_articles=None,
            _collected_payload=batched_articles if on_new_articles is not None else None,
        )
        total_new += int(result.get("new_articles", 0))
        if result.get("error"):
            errors.append(f"{channel.name}: {result['error']}")

    if batched_articles and on_new_articles is not None:
        try:
            on_new_articles(batched_articles)
        except Exception as exc:
            logger.warning("Batched on_new_articles hook failed: %s", exc)

    return {
        "channels_scraped": len(channels),
        "new_articles": total_new,
        "errors": errors,
    }


def scrape_all_channels(
    db: Session,
    predictor_fn: PredictorFn | None = None,
    on_new_articles: OnNewArticlesHook | None = None,
) -> dict[str, Any]:
    """Synchronous wrapper around `scrape_all_channels_async`."""
    return _run_coro_sync(
        scrape_all_channels_async(
            db, predictor_fn=predictor_fn, on_new_articles=on_new_articles
        )
    )
