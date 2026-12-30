"""Dynamic RSS and article scraping package with SSRF protection."""

from app.scraper.channels import DEFAULT_CHANNELS, seed_default_channels, slugify_channel
from app.scraper.fetcher import SSRFError, fetch_url, is_safe_url, validate_url_or_raise
from app.scraper.parser import extract_article_text, parse_feed
from app.scraper.service import (
    fetch_and_extract_url,
    fetch_and_extract_url_async,
    hash_url,
    normalize_title,
    normalize_url,
    scrape_all_channels,
    scrape_all_channels_async,
    scrape_channel,
    scrape_channel_async,
)

__all__ = [
    "DEFAULT_CHANNELS",
    "SSRFError",
    "extract_article_text",
    "fetch_and_extract_url",
    "fetch_and_extract_url_async",
    "fetch_url",
    "hash_url",
    "is_safe_url",
    "normalize_title",
    "normalize_url",
    "parse_feed",
    "scrape_all_channels",
    "scrape_all_channels_async",
    "scrape_channel",
    "scrape_channel_async",
    "seed_default_channels",
    "slugify_channel",
    "validate_url_or_raise",
]
