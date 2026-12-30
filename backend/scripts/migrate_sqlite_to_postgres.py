"""Idempotent SQLite -> PostgreSQL migration utility for SwanNews.

Usage (from backend/):
    python scripts/migrate_sqlite_to_postgres.py --dry-run
    python scripts/migrate_sqlite_to_postgres.py \
        --source data/fnd.db \
        --target postgresql+psycopg2://postgres:PASSWORD@127.0.0.1:5432/swannews
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure `backend/` is importable when invoked as `python scripts/migrate_sqlite_to_postgres.py`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.models.orm  # noqa: F401
from app.core.config import settings
from app.core.db import Base, build_engine
from app.models.orm import Article, Channel, VerificationReport


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sqlite_url_from_path(raw: str) -> str:
    if "://" in raw:
        return raw
    path = Path(raw)
    if not path.is_absolute():
        path = BACKEND_DIR / path
    if not path.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {path}")
    return f"sqlite:///{path.resolve().as_posix()}"


def _reset_pg_sequence(conn: Any, table_name: str, pk_col: str = "id") -> None:
    seq_name = conn.execute(
        text("SELECT pg_get_serial_sequence(:tbl, :col)"),
        {"tbl": table_name, "col": pk_col},
    ).scalar()
    if not seq_name:
        return
    max_id = conn.execute(text(f"SELECT MAX({pk_col}) FROM {table_name}")).scalar()
    if max_id is None:
        conn.execute(text("SELECT setval(:seq, 1, false)"), {"seq": seq_name})
    else:
        conn.execute(text("SELECT setval(:seq, :val, true)"), {"seq": seq_name, "val": int(max_id)})


def _copy_rows(src_session: Session, dst_session: Session) -> dict[str, dict[str, int]]:
    stats: dict[str, dict[str, int]] = {
        "channels": {"inserted": 0, "skipped": 0},
        "articles": {"inserted": 0, "skipped": 0},
        "verification_reports": {"inserted": 0, "skipped": 0},
    }

    # 1. Channels (deduplicate by id, slug, or rss_url)
    existing_ch_ids = set(dst_session.scalars(select(Channel.id)).all())
    existing_ch_slugs = set(dst_session.scalars(select(Channel.slug)).all())
    existing_ch_urls = set(dst_session.scalars(select(Channel.rss_url)).all())
    channel_id_map: dict[int, int] = {}

    for ch in src_session.scalars(select(Channel).order_by(Channel.id)).all():
        if ch.id in existing_ch_ids or ch.slug in existing_ch_slugs or ch.rss_url in existing_ch_urls:
            match = dst_session.scalar(
                select(Channel.id).where(
                    (Channel.id == ch.id)
                    | (Channel.slug == ch.slug)
                    | (Channel.rss_url == ch.rss_url)
                )
            )
            if match is not None:
                channel_id_map[ch.id] = match
            stats["channels"]["skipped"] += 1
            continue

        dst_session.add(
            Channel(
                id=ch.id,
                name=ch.name,
                slug=ch.slug,
                region=ch.region,
                category=ch.category,
                rss_url=ch.rss_url,
                homepage_url=ch.homepage_url,
                reliability_tier=ch.reliability_tier,
                enabled=ch.enabled,
                last_scraped_at=_as_utc(ch.last_scraped_at),
                last_error=ch.last_error,
                created_at=_as_utc(ch.created_at),
            )
        )
        channel_id_map[ch.id] = ch.id
        existing_ch_ids.add(ch.id)
        existing_ch_slugs.add(ch.slug)
        existing_ch_urls.add(ch.rss_url)
        stats["channels"]["inserted"] += 1

    dst_session.flush()

    # 2. Articles (deduplicate by id or url)
    existing_art_ids = set(dst_session.scalars(select(Article.id)).all())
    existing_art_urls = set(dst_session.scalars(select(Article.url)).all())

    for art in src_session.scalars(select(Article).order_by(Article.id)).all():
        if art.id in existing_art_ids or art.url in existing_art_urls:
            stats["articles"]["skipped"] += 1
            continue
        mapped_channel_id = channel_id_map.get(art.channel_id)
        if mapped_channel_id is None:
            stats["articles"]["skipped"] += 1
            continue

        dst_session.add(
            Article(
                id=art.id,
                channel_id=mapped_channel_id,
                title=art.title,
                url=art.url,
                url_hash=art.url_hash,
                normalized_title=art.normalized_title,
                summary=art.summary,
                full_text=art.full_text,
                author=art.author,
                image_url=art.image_url,
                category=art.category,
                published_at=_as_utc(art.published_at),
                scraped_at=_as_utc(art.scraped_at),
                ml_label=art.ml_label,
                ml_credibility_score=art.ml_credibility_score,
                ml_confidence=art.ml_confidence,
                ml_terms_json=art.ml_terms_json,
                verdict=art.verdict,
                verdict_confidence=art.verdict_confidence,
                analysis_json=art.analysis_json,
                analyzed_at=_as_utc(art.analyzed_at),
            )
        )
        existing_art_ids.add(art.id)
        existing_art_urls.add(art.url)
        stats["articles"]["inserted"] += 1

    # 3. Verification reports (deduplicate by id)
    existing_rep_ids = set(dst_session.scalars(select(VerificationReport.id)).all())
    for rep in src_session.scalars(select(VerificationReport).order_by(VerificationReport.id)).all():
        if rep.id in existing_rep_ids:
            stats["verification_reports"]["skipped"] += 1
            continue
        dst_session.add(
            VerificationReport(
                id=rep.id,
                input_text=rep.input_text,
                input_url=rep.input_url,
                input_title=rep.input_title,
                ml_label=rep.ml_label,
                ml_credibility_score=rep.ml_credibility_score,
                verdict=rep.verdict,
                confidence=rep.confidence,
                provider_used=rep.provider_used,
                report_json=rep.report_json,
                created_at=_as_utc(rep.created_at),
            )
        )
        existing_rep_ids.add(rep.id)
        stats["verification_reports"]["inserted"] += 1

    dst_session.commit()
    return stats


def _redact_url(url: str) -> str:
    if "@" not in url or "://" not in url:
        return url
    scheme, rest = url.split("://", 1)
    creds, host = rest.rsplit("@", 1)
    user = creds.split(":", 1)[0]
    return f"{scheme}://{user}:***@{host}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate SwanNews data from SQLite to PostgreSQL.")
    parser.add_argument(
        "--source",
        default=str(BACKEND_DIR / "data" / "fnd.db"),
        help="Path or SQLAlchemy URL of source SQLite DB (default: backend/data/fnd.db).",
    )
    parser.add_argument(
        "--target",
        default="",
        help="Target SQLAlchemy URL (defaults to settings.database_url if PostgreSQL).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect source row counts without writing to target DB.",
    )
    args = parser.parse_args()

    source_url = _sqlite_url_from_path(args.source)
    src_engine: Engine = create_engine(source_url, future=True)

    with Session(src_engine) as src_session:
        src_counts = {
            "channels": int(src_session.scalar(select(func.count(Channel.id))) or 0),
            "articles": int(src_session.scalar(select(func.count(Article.id))) or 0),
            "verification_reports": int(
                src_session.scalar(select(func.count(VerificationReport.id))) or 0
            ),
        }

    print(f"Source SQLite: {source_url}")
    print(
        f"Source rows  : channels={src_counts['channels']}, "
        f"articles={src_counts['articles']}, "
        f"verification_reports={src_counts['verification_reports']}"
    )

    if args.dry_run:
        target_preview = args.target.strip() or settings.database_url
        print(f"Target (dry) : {_redact_url(target_preview)}")
        print("Dry run complete — no target writes performed.")
        src_engine.dispose()
        return 0

    target_url = (args.target or "").strip() or settings.database_url
    if target_url.lower().startswith("sqlite:") and not args.target:
        print(
            "ERROR: Target resolved to SQLite. Pass --target postgresql+psycopg2://... "
            "or configure PostgreSQL in backend/.env.",
            file=sys.stderr,
        )
        src_engine.dispose()
        return 1

    print(f"Target DB    : {_redact_url(target_url)}")
    dst_engine = build_engine(target_url)
    Base.metadata.create_all(bind=dst_engine)

    with Session(src_engine) as src_session, Session(dst_engine) as dst_session:
        stats = _copy_rows(src_session, dst_session)

    if dst_engine.dialect.name == "postgresql":
        with dst_engine.begin() as conn:
            for table in ("channels", "articles", "verification_reports"):
                _reset_pg_sequence(conn, table)

    for table, counts in stats.items():
        print(f"  {table:22s}: inserted={counts['inserted']}, skipped={counts['skipped']}")

    dst_engine.dispose()
    src_engine.dispose()
    print("Migration complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
