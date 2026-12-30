"""Command-line tool to scrape live news channels, run ML scoring, and verify via RAG+LLM.

Usage (from backend/):
    python -m app.scraper.cli                        # scrape all enabled channels + ML score + RAG index
    python -m app.scraper.cli --channel ndtv-top-stories
    python -m app.scraper.cli --analyze --limit 20   # also run RAG+LLM/fallback verdicts on unanalyzed articles
    python -m app.scraper.cli --skip-scrape --analyze --limit 140
"""

from __future__ import annotations

import argparse
import asyncio
import json

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.db import SessionLocal, init_db, utc_now
from app.llm.verifier import verify_claim
from app.ml.predictor import predict_text
from app.models.orm import Article, Channel
from app.rag.retriever import index_articles, retrieve
from app.scraper.channels import seed_default_channels
from app.scraper.service import (
    build_prediction_text,
    scrape_all_channels_async,
    scrape_channel_async,
)


async def _analyze_pending(limit: int, channel_slug: str | None = None) -> dict[str, object]:
    verdicts: dict[str, int] = {}
    with SessionLocal() as db:
        stmt = (
            select(Article)
            .options(joinedload(Article.channel))
            .where(Article.verdict.is_(None))
        )
        if channel_slug:
            stmt = stmt.join(Channel, Article.channel_id == Channel.id).where(
                Channel.slug == channel_slug
            )
        rows = list(
            db.scalars(
                stmt.order_by(Article.published_at.desc(), Article.scraped_at.desc()).limit(limit)
            ).all()
        )
        for article in rows:
            body_text = (article.full_text or article.summary or "").strip()
            combined_text = f"{article.title}\n\n{body_text}".strip() if body_text else article.title
            ml_raw = predict_text(
                build_prediction_text(article.title, article.summary, article.full_text)
            )
            evidence = retrieve(
                query=f"{article.title}. {body_text[:600]}".strip(),
                top_k=6,
                exclude_url=article.url,
            )
            report = await verify_claim(
                text=combined_text,
                title=article.title,
                source_url=article.url,
                source_name=article.channel.name if article.channel else None,
                evidence=evidence,
                ml_result=ml_raw,
            )
            article.ml_label = ml_raw.get("label")
            article.ml_credibility_score = float(ml_raw["credibility_score"])
            article.ml_confidence = ml_raw.get("confidence")
            article.ml_terms_json = json.dumps(
                {
                    "model_name": ml_raw.get("model_name", ""),
                    "top_positive_terms": ml_raw.get("top_positive_terms", []),
                    "top_negative_terms": ml_raw.get("top_negative_terms", []),
                }
            )
            article.verdict = str(report["verdict"])
            article.verdict_confidence = int(report["confidence"])
            article.analysis_json = json.dumps(report)
            article.analyzed_at = utc_now()
            verdicts[article.verdict] = verdicts.get(article.verdict, 0) + 1
            print(
                f"  [{article.id:3d}] {article.verdict:22s} (conf={article.verdict_confidence:2d}% "
                f"ml={article.ml_credibility_score:.2f}) | {article.title[:70]}"
            )
        db.commit()
    return {"analyzed": sum(verdicts.values()), "verdicts": verdicts}


async def _main() -> None:
    parser = argparse.ArgumentParser(description="SwanNews scraper & prediction CLI")
    parser.add_argument("--channel", help="Scrape/analyze a single channel slug", default=None)
    parser.add_argument("--skip-scrape", action="store_true", help="Skip fetching RSS feeds")
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Run full RAG + LLM/fallback verification on unanalyzed articles",
    )
    parser.add_argument("--limit", type=int, default=25, help="Max articles to analyze")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        seed_default_channels(db)
        if not args.skip_scrape:
            if args.channel:
                ch = db.scalar(select(Channel).where(Channel.slug == args.channel))
                if ch is None:
                    raise SystemExit(f"Channel slug not found: {args.channel}")
                res = await scrape_channel_async(
                    db, ch, predictor_fn=predict_text, on_new_articles=index_articles
                )
            else:
                res = await scrape_all_channels_async(
                    db, predictor_fn=predict_text, on_new_articles=index_articles
                )
            print("Scrape result:", json.dumps(res, indent=2))

    if args.analyze:
        print(f"\nRunning RAG + verification on up to {args.limit} unanalyzed articles...")
        stats = await _analyze_pending(limit=args.limit, channel_slug=args.channel)
        print("Analysis summary:", json.dumps(stats, indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
