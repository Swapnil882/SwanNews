from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app import main as app_main
from app.api.v1 import articles as articles_router
from app.api.v1 import channels as channels_router
from app.api.v1 import health as health_router
from app.api.v1 import verify as verify_router
from app.core.db import Base, get_db, init_db
from app.rag import retriever as rag_retriever
from app.rag.store import HybridEvidenceStore
from app.scraper.channels import seed_default_channels


@pytest.fixture()
def temp_db_session(tmp_path: Path) -> Generator[tuple[Session, sessionmaker[Session], object], None, None]:
    """Provide an isolated SQLite database engine, session factory, and live session."""
    db_file = tmp_path / "test_fnd.db"
    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        future=True,
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    init_db(test_engine)
    session = TestingSessionLocal()
    try:
        yield session, TestingSessionLocal, test_engine
    finally:
        session.close()
        test_engine.dispose()


@pytest.fixture()
def temp_rag_store(tmp_path: Path) -> HybridEvidenceStore:
    """Provide an isolated HybridEvidenceStore backed by a temporary directory."""
    index_dir = tmp_path / "rag_index"
    return HybridEvidenceStore(index_dir=index_dir, auto_configure_dense=False)


@pytest.fixture()
def api_client(
    temp_db_session: tuple[Session, sessionmaker[Session], object],
    temp_rag_store: HybridEvidenceStore,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to isolated temp SQLite DB and temp RAG store."""
    _session, TestingSessionLocal, test_engine = temp_db_session

    monkeypatch.setenv("SWANNEWS_DISABLE_STARTUP_TASKS", "1")
    monkeypatch.setenv("LLM_PROVIDER", "fallback")

    # Ensure lifespan initializes and seeds the isolated test DB, not backend/data/fnd.db.
    monkeypatch.setattr(app_main, "init_db", lambda: init_db(test_engine))
    monkeypatch.setattr(app_main, "SessionLocal", TestingSessionLocal)

    # Seed isolated test channels cleanly before TestClient starts.
    with TestingSessionLocal() as db:
        seed_default_channels(db)

    # Point all RAG calls at the isolated temp store.
    monkeypatch.setattr(rag_retriever, "get_evidence_store", lambda index_dir=None: temp_rag_store)
    monkeypatch.setattr(health_router, "get_evidence_store", lambda: temp_rag_store)

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    # Keep router references using the isolated store during retrieve/index_articles.
    orig_retrieve = rag_retriever.retrieve
    orig_index_articles = rag_retriever.index_articles
    monkeypatch.setattr(
        articles_router,
        "retrieve",
        lambda query, top_k=6, exclude_url=None, corpus_filter=None: orig_retrieve(
            query=query,
            top_k=top_k,
            exclude_url=exclude_url,
            corpus_filter=corpus_filter,
            store=temp_rag_store,
        ),
    )
    monkeypatch.setattr(
        verify_router,
        "retrieve",
        lambda query, top_k=6, exclude_url=None, corpus_filter=None: orig_retrieve(
            query=query,
            top_k=top_k,
            exclude_url=exclude_url,
            corpus_filter=corpus_filter,
            store=temp_rag_store,
        ),
    )
    monkeypatch.setattr(
        channels_router,
        "index_articles",
        lambda articles: orig_index_articles(articles, store=temp_rag_store),
    )

    app_main.app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app_main.app) as client:
            yield client
    finally:
        app_main.app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
