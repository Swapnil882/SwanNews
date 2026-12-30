"""Initial SwanNews schema: channels, articles, verification_reports.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-31
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _utc_datetime() -> sa.DateTime:
    return sa.DateTime(timezone=True).with_variant(sa.DateTime(timezone=False), "sqlite")


def upgrade() -> None:
    op.create_table(
        "channels",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column("region", sa.String(length=60), nullable=False, server_default="Global"),
        sa.Column("category", sa.String(length=80), nullable=False, server_default="General"),
        sa.Column("rss_url", sa.String(length=512), nullable=False),
        sa.Column("homepage_url", sa.String(length=512), nullable=True),
        sa.Column(
            "reliability_tier", sa.String(length=32), nullable=False, server_default="user_added"
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_scraped_at", _utc_datetime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", _utc_datetime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rss_url"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_channels_slug", "channels", ["slug"], unique=True)
    op.create_index("ix_channels_region", "channels", ["region"], unique=False)
    op.create_index("ix_channels_enabled", "channels", ["enabled"], unique=False)

    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("channel_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("normalized_title", sa.String(length=500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("full_text", sa.Text(), nullable=True),
        sa.Column("author", sa.String(length=200), nullable=True),
        sa.Column("image_url", sa.String(length=1024), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("published_at", _utc_datetime(), nullable=True),
        sa.Column("scraped_at", _utc_datetime(), nullable=False),
        sa.Column("ml_label", sa.String(length=32), nullable=True),
        sa.Column("ml_credibility_score", sa.Float(), nullable=True),
        sa.Column("ml_confidence", sa.String(length=32), nullable=True),
        sa.Column("ml_terms_json", sa.Text(), nullable=True),
        sa.Column("verdict", sa.String(length=48), nullable=True),
        sa.Column("verdict_confidence", sa.Integer(), nullable=True),
        sa.Column("analysis_json", sa.Text(), nullable=True),
        sa.Column("analyzed_at", _utc_datetime(), nullable=True),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("url"),
    )
    op.create_index("ix_articles_channel_id", "articles", ["channel_id"], unique=False)
    op.create_index("ix_articles_url_hash", "articles", ["url_hash"], unique=False)
    op.create_index(
        "ix_articles_normalized_title", "articles", ["normalized_title"], unique=False
    )
    op.create_index("ix_articles_published_at", "articles", ["published_at"], unique=False)
    op.create_index("ix_articles_scraped_at", "articles", ["scraped_at"], unique=False)
    op.create_index("ix_articles_verdict", "articles", ["verdict"], unique=False)

    op.create_table(
        "verification_reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("input_text", sa.Text(), nullable=True),
        sa.Column("input_url", sa.String(length=1024), nullable=True),
        sa.Column("input_title", sa.String(length=500), nullable=True),
        sa.Column("ml_label", sa.String(length=32), nullable=True),
        sa.Column("ml_credibility_score", sa.Float(), nullable=True),
        sa.Column("verdict", sa.String(length=48), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider_used", sa.String(length=80), nullable=False, server_default="fallback"),
        sa.Column("report_json", sa.Text(), nullable=False),
        sa.Column("created_at", _utc_datetime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_verification_reports_verdict", "verification_reports", ["verdict"], unique=False
    )
    op.create_index(
        "ix_verification_reports_created_at", "verification_reports", ["created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_verification_reports_created_at", table_name="verification_reports")
    op.drop_index("ix_verification_reports_verdict", table_name="verification_reports")
    op.drop_table("verification_reports")

    op.drop_index("ix_articles_verdict", table_name="articles")
    op.drop_index("ix_articles_scraped_at", table_name="articles")
    op.drop_index("ix_articles_published_at", table_name="articles")
    op.drop_index("ix_articles_normalized_title", table_name="articles")
    op.drop_index("ix_articles_url_hash", table_name="articles")
    op.drop_index("ix_articles_channel_id", table_name="articles")
    op.drop_table("articles")

    op.drop_index("ix_channels_enabled", table_name="channels")
    op.drop_index("ix_channels_region", table_name="channels")
    op.drop_index("ix_channels_slug", table_name="channels")
    op.drop_table("channels")
