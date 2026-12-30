from __future__ import annotations

import re
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.orm import Channel

DEFAULT_CHANNELS: list[dict[str, Any]] = [
    # India
    {
        "name": "The Hindu",
        "slug": "the-hindu",
        "region": "India",
        "category": "National",
        "rss_url": "https://www.thehindu.com/news/national/feeder/default.rss",
        "homepage_url": "https://www.thehindu.com",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "NDTV Top Stories",
        "slug": "ndtv-top-stories",
        "region": "India",
        "category": "Top Stories",
        "rss_url": "https://feeds.feedburner.com/ndtvnews-top-stories",
        "homepage_url": "https://www.ndtv.com",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "Times of India",
        "slug": "times-of-india",
        "region": "India",
        "category": "Top Stories",
        "rss_url": "https://timesofindia.indiatimes.com/rssfeedstopstories.cms",
        "homepage_url": "https://timesofindia.indiatimes.com",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "The Indian Express",
        "slug": "the-indian-express",
        "region": "India",
        "category": "General",
        "rss_url": "https://indianexpress.com/feed/",
        "homepage_url": "https://indianexpress.com",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "AltNews",
        "slug": "altnews",
        "region": "India",
        "category": "Fact-Check",
        "rss_url": "https://www.altnews.in/feed/",
        "homepage_url": "https://www.altnews.in",
        "reliability_tier": "fact_check",
        "enabled": True,
    },
    # Global
    {
        "name": "BBC World News",
        "slug": "bbc-world-news",
        "region": "Global",
        "category": "World",
        "rss_url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "homepage_url": "https://www.bbc.com/news/world",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "The Guardian World",
        "slug": "the-guardian-world",
        "region": "Global",
        "category": "World",
        "rss_url": "https://www.theguardian.com/world/rss",
        "homepage_url": "https://www.theguardian.com/world",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "NPR News",
        "slug": "npr-news",
        "region": "Global",
        "category": "General",
        "rss_url": "https://feeds.npr.org/1001/rss.xml",
        "homepage_url": "https://www.npr.org",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "Al Jazeera English",
        "slug": "al-jazeera-english",
        "region": "Global",
        "category": "World",
        "rss_url": "https://www.aljazeera.com/xml/rss/all.xml",
        "homepage_url": "https://www.aljazeera.com",
        "reliability_tier": "mainstream",
        "enabled": True,
    },
    {
        "name": "PolitiFact",
        "slug": "politifact",
        "region": "Global",
        "category": "Fact-Check",
        "rss_url": "https://www.politifact.com/rss/factchecks/",
        "homepage_url": "https://www.politifact.com",
        "reliability_tier": "fact_check",
        "enabled": True,
    },
]

_DEPRECATED_RSS_URLS: dict[str, str] = {
    "https://www.politifact.com/rss/all/": "https://www.politifact.com/rss/factchecks/",
}


def slugify_channel(name: str) -> str:
    """Create a URL-safe slug for a channel name."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().strip()).strip("-")
    return slug or "channel"


def seed_default_channels(db: Session) -> int:
    """Idempotently seed curated India and Global news/fact-check RSS channels.

    Also migrates known deprecated default RSS URLs (e.g. old PolitiFact `/rss/all/`).
    Returns the number of newly inserted channels.
    """
    created = 0
    updated = 0
    for preset in DEFAULT_CHANNELS:
        existing = db.scalar(
            select(Channel).where(
                or_(Channel.slug == preset["slug"], Channel.rss_url == preset["rss_url"])
            )
        )
        if existing is not None:
            replacement = _DEPRECATED_RSS_URLS.get(existing.rss_url)
            if replacement and replacement == preset["rss_url"]:
                existing.rss_url = replacement
                existing.last_error = None
                updated += 1
            continue
        db.add(Channel(**preset))
        created += 1

    if created or updated:
        db.commit()
    return created
