from __future__ import annotations

import asyncio
import logging
import os
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.api.v1 import articles, channels, health, models, verify
from app.core.config import settings
from app.core.db import SessionLocal, init_db
from app.ml.predictor import is_model_loaded, predict_text
from app.models.orm import Article
from app.rag.retriever import get_evidence_store, index_articles, index_liar_corpus
from app.scraper.channels import seed_default_channels
from app.scraper.service import scrape_all_channels_async

logger = logging.getLogger(__name__)


def _bootstrap_rag_index() -> None:
    """Idempotently populate the RAG evidence store with LIAR facts and stored articles."""
    try:
        store = get_evidence_store()
        stats = store.stats()

        train_csv = settings.PROCESSED_DATA_DIR / "train.csv"
        if int(stats.get("liar_chunks", 0)) == 0:
            if train_csv.exists():
                added = index_liar_corpus(train_csv, store=store)
                logger.info("Startup RAG indexing: added %d LIAR chunks", added)
            else:
                logger.warning("LIAR train CSV not found at %s; skipping corpus indexing.", train_csv)

        if int(stats.get("live_news_chunks", 0)) == 0:
            with SessionLocal() as db:
                rows = list(
                    db.scalars(select(Article).options(joinedload(Article.channel))).all()
                )
                article_dicts = [
                    {
                        "id": a.id,
                        "title": a.title,
                        "url": a.url,
                        "summary": a.summary,
                        "full_text": a.full_text,
                        "source_name": a.channel.name if a.channel else "Live News Source",
                        "channel_name": a.channel.name if a.channel else "Live News Source",
                        "region": a.channel.region if a.channel else "",
                        "category": a.category,
                        "published_at": a.published_at.isoformat() if a.published_at else None,
                    }
                    for a in rows
                ]
            if article_dicts:
                added = index_articles(article_dicts, store=store)
                logger.info("Startup RAG indexing: added %d live_news chunks from DB", added)
    except Exception as exc:
        logger.warning("Startup RAG indexing failed (continuing without blocking API): %s", exc)


async def _periodic_scrape_loop(interval_minutes: int) -> None:
    interval_seconds = max(60, interval_minutes * 60)
    logger.info("Periodic RSS scraper enabled (every %d minute(s)).", interval_minutes)
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            with SessionLocal() as db:
                result = await scrape_all_channels_async(
                    db,
                    predictor_fn=predict_text,
                    on_new_articles=index_articles,
                )
            logger.info(
                "Scheduled scrape finished: channels=%s new_articles=%s errors=%d",
                result.get("channels_scraped"),
                result.get("new_articles"),
                len(result.get("errors", [])),
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Scheduled scrape iteration failed: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize DB, seed default channels, warm ML model, bootstrap RAG, and start scheduler."""
    init_db()
    with SessionLocal() as db:
        seeded = seed_default_channels(db)
        if seeded:
            logger.info("Seeded %d default news channels.", seeded)

    try:
        if is_model_loaded():
            logger.info("ML credibility model loaded and ready.")
        else:
            logger.warning(
                "ML model artifact not found yet; API will start in degraded ML mode until trained."
            )
    except Exception as exc:
        logger.warning("Failed warming ML model on startup: %s", exc)

    scheduler_task: asyncio.Task[None] | None = None
    if os.getenv("SWANNEWS_DISABLE_STARTUP_TASKS") != "1":
        rag_thread = threading.Thread(
            target=_bootstrap_rag_index,
            name="swannews-rag-bootstrap",
            daemon=True,
        )
        rag_thread.start()

        if settings.SCRAPE_INTERVAL_MINUTES > 0:
            scheduler_task = asyncio.create_task(
                _periodic_scrape_loop(settings.SCRAPE_INTERVAL_MINUTES)
            )

    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="SwanNews — Fake News Detection API",
    version="2.0.0",
    description=(
        "Full-stack news aggregation, calibrated text-only ML credibility scoring, "
        "hybrid RAG evidence retrieval, and pluggable LLM claim verification."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(health.router, prefix=API_PREFIX)
app.include_router(channels.router, prefix=API_PREFIX)
app.include_router(articles.router, prefix=API_PREFIX)
app.include_router(verify.router, prefix=API_PREFIX)
app.include_router(models.router, prefix=API_PREFIX)


@app.get("/", tags=["root"])
def root_info() -> dict[str, Any]:
    """Basic API metadata pointing callers to interactive documentation."""
    return {
        "name": app.title,
        "version": app.version,
        "docs": "/docs",
        "health": f"{API_PREFIX}/health",
    }
