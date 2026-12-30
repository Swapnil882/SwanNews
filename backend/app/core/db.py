from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, TypeDecorator, create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Cross-dialect UTC timestamp type.

    Uses ``TIMESTAMPTZ`` (``DateTime(timezone=True)``) on PostgreSQL and naive UTC
    ``DATETIME`` on SQLite, while always returning timezone-aware UTC ``datetime`` objects.
    """

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(DateTime(timezone=True))
        return dialect.type_descriptor(DateTime(timezone=False))

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        aware_utc = (
            value.replace(tzinfo=timezone.utc)
            if value.tzinfo is None
            else value.astimezone(timezone.utc)
        )
        if dialect.name == "postgresql":
            return aware_utc
        return aware_utc.replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, _dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    pass


def _prepare_sqlite_parent(db_url: str) -> None:
    if not db_url.startswith("sqlite:///"):
        return
    raw_path = db_url[len("sqlite:///") :]
    if not raw_path or raw_path == ":memory:":
        return
    Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


def build_engine(db_url: str) -> Engine:
    """Build a SQLAlchemy 2.0 Engine configured for either SQLite or PostgreSQL."""
    is_sqlite = db_url.lower().startswith("sqlite:")
    if is_sqlite:
        _prepare_sqlite_parent(db_url)
        eng = create_engine(
            db_url,
            future=True,
            pool_pre_ping=True,
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
            finally:
                cursor.close()

        return eng

    return create_engine(
        db_url,
        future=True,
        pool_pre_ping=True,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_recycle=settings.DB_POOL_RECYCLE,
    )


engine: Engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all ORM tables if they do not yet exist."""
    import app.models.orm  # noqa: F401  # ensure models are registered on Base.metadata

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)


def check_db_connection(target_engine: Engine | None = None) -> dict[str, Any]:
    """Run a lightweight ``SELECT 1`` check and return connection health without secrets."""
    eng = target_engine or engine
    dialect = eng.dialect.name
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"ok": True, "dialect": dialect, "error": None}
    except Exception as exc:
        return {"ok": False, "dialect": dialect, "error": type(exc).__name__}


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
