from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.llm.providers import get_provider
from app.ml.predictor import is_model_loaded
from app.models.orm import Article, Channel
from app.rag.retriever import get_evidence_store
from app.schemas import HealthResponse, RAGStatsOut

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(db: Session = Depends(get_db)) -> HealthResponse:
    """Return service health, DB dialect & counts, ML status, RAG stats, and active LLM provider."""
    db_articles = int(db.scalar(select(func.count(Article.id))) or 0)
    db_channels = int(db.scalar(select(func.count(Channel.id))) or 0)

    try:
        ml_loaded = bool(is_model_loaded())
    except Exception as exc:
        logger.warning("Failed checking ML model load status: %s", exc)
        ml_loaded = False

    try:
        raw_stats = get_evidence_store().stats()
        rag_stats = RAGStatsOut(**raw_stats)
    except Exception as exc:
        logger.warning("Failed reading RAG store stats: %s", exc)
        rag_stats = RAGStatsOut()

    try:
        llm_provider = get_provider().name
    except Exception as exc:
        logger.warning("Failed detecting configured LLM provider: %s", exc)
        llm_provider = "fallback"

    return HealthResponse(
        status="ok",
        db_articles=db_articles,
        db_channels=db_channels,
        db_dialect=settings.db_dialect,
        ml_model_loaded=ml_loaded,
        rag_stats=rag_stats,
        llm_provider=llm_provider,
    )
