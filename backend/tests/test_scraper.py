from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orm import Article, Channel
from app.scraper.fetcher import is_safe_url, validate_url_or_raise, SSRFError
from app.scraper.parser import extract_article_text, parse_feed
from app.scraper.service import (
    _persist_channel_entries,
    build_prediction_text,
    hash_url,
    normalize_title,
)

RSS_CONTENT_ENCODED_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>Feed With Content</title>
    <item>
      <title>Deal Reached on Screen Time</title>
      <link>https://example.com/news/deal#publisher=newsstand</link>
      <description>Short 1-line summary.</description>
      <content:encoded><![CDATA[<p>Much longer full article lead text coming directly from content:encoded inside the RSS feed itself.</p>]]></content:encoded>
    </item>
  </channel>
</rss>
"""

RSS_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
  <channel>
    <title>Example News</title>
    <item>
      <title>Central Bank Holds Benchmark Rates Steady</title>
      <link>https://example.com/news/rates-steady?utm_source=rss</link>
      <description><![CDATA[<p>Policymakers cited moderating inflation and steady growth.</p>]]></description>
      <author>Jane Reporter</author>
      <pubDate>Tue, 29 Dec 2026 10:00:00 GMT</pubDate>
      <category>Economy</category>
      <media:thumbnail url="https://example.com/img/rates.jpg" />
    </item>
  </channel>
</rss>
"""

ATOM_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom Feed</title>
  <entry>
    <title>Solar Capacity Hits New Quarterly Record</title>
    <link href="https://example.org/energy/solar-record" rel="alternate" />
    <summary>Utilities added 12 GW of utility-scale solar panels last quarter.</summary>
    <author><name>Alex Energy</name></author>
    <updated>2026-12-29T12:30:00Z</updated>
  </entry>
</feed>
"""

HTML_FIXTURE = """<!doctype html>
<html>
  <head>
    <title>Grid Storage Report - Example Daily</title>
    <meta property="og:title" content="Grid Storage Expands Nationwide" />
    <meta property="og:image" content="https://example.com/storage.jpg" />
    <meta name="description" content="Battery capacity doubled in 2026." />
    <meta name="author" content="Sam Writer" />
  </head>
  <body>
    <header><nav>Skip nav links should be removed completely</nav></header>
    <script>console.log("tracking payload");</script>
    <style>.hidden { display: none; }</style>
    <article>
      <p>National grid battery storage capacity doubled during the calendar year according to official utility filings.</p>
      <p>Energy regulators said faster interconnection rules helped regional projects come online ahead of schedule.</p>
    </article>
    <footer>Copyright notice should not appear in article body</footer>
  </body>
</html>
"""


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://127.0.0.1/admin",
        "http://localhost:8000/api/v1/health",
        "http://[::1]/secret",
        "http://10.0.0.5/internal",
        "http://172.16.0.1/router",
        "http://192.168.1.10/feed",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "ftp://example.com/feed.xml",
        "http://user:pass@93.184.216.34/private",
        "http://0.0.0.0/",
    ],
)
def test_ssrf_blocks_unsafe_urls(blocked_url: str) -> None:
    assert is_safe_url(blocked_url) is False
    with pytest.raises(SSRFError):
        validate_url_or_raise(blocked_url)


def test_ssrf_allows_public_literal_ip() -> None:
    assert is_safe_url("https://93.184.216.34/news") is True


def test_parse_rss_and_atom_feeds() -> None:
    rss_entries = parse_feed(RSS_FIXTURE, "https://example.com/rss.xml")
    assert len(rss_entries) == 1
    assert rss_entries[0]["title"] == "Central Bank Holds Benchmark Rates Steady"
    assert rss_entries[0]["url"].startswith("https://example.com/news/rates-steady")
    assert "moderating inflation" in (rss_entries[0]["summary"] or "")

    atom_entries = parse_feed(ATOM_FIXTURE, "https://example.org/atom.xml")
    assert len(atom_entries) == 1
    assert atom_entries[0]["title"] == "Solar Capacity Hits New Quarterly Record"
    assert atom_entries[0]["url"] == "https://example.org/energy/solar-record"
    assert atom_entries[0]["author"] == "Alex Energy"


def test_extract_article_text_strips_boilerplate() -> None:
    extracted = extract_article_text(HTML_FIXTURE, "https://example.com/storage")
    assert extracted["title"] == "Grid Storage Expands Nationwide"
    assert extracted["image_url"] == "https://example.com/storage.jpg"
    assert extracted["author"] == "Sam Writer"
    body = extracted["text"]
    assert "battery storage capacity doubled" in body
    assert "Skip nav links" not in body
    assert "tracking payload" not in body
    assert "Copyright notice" not in body


def test_url_hash_title_dedup_and_hooks(temp_db_session: tuple[Session, object, object]) -> None:
    db, _factory, _engine = temp_db_session
    channel = Channel(
        name="Test Wire",
        slug="test-wire",
        region="Global",
        category="General",
        rss_url="https://93.184.216.34/rss.xml",
        reliability_tier="mainstream",
        enabled=True,
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)

    assert hash_url("https://example.com/a?utm_source=x") == hash_url("https://example.com/a")
    assert normalize_title("Breaking: Rates Hold Steady!") == "breaking rates hold steady"

    scored: list[str] = []
    hooked: list[list[dict]] = []

    def fake_predictor(text: str) -> dict:
        scored.append(text)
        return {
            "label": "credible",
            "credibility_score": 0.72,
            "confidence": "high",
            "model_name": "mock-model",
            "top_positive_terms": [{"term": "report", "weight": 0.3}],
            "top_negative_terms": [],
        }

    entries = [
        {
            "title": "Markets Rally on Trade Deal!",
            "url": "https://example.com/markets?utm_campaign=1",
            "summary": "Equities climbed after negotiators finalized the trade framework.",
        },
        # Duplicate via URL tracking param normalization
        {
            "title": "Different Headline Same URL",
            "url": "https://example.com/markets?utm_campaign=2",
            "summary": "Duplicate url entry.",
        },
        # Duplicate via normalized title
        {
            "title": "markets rally on trade deal",
            "url": "https://example.com/markets-mirror",
            "summary": "Duplicate title entry.",
        },
    ]

    new_count, skipped = _persist_channel_entries(
        db,
        channel,
        entries,
        predictor_fn=fake_predictor,
        on_new_articles=lambda payload: hooked.append(payload),
    )
    assert new_count == 1
    assert skipped == 2
    assert len(scored) == 1
    assert len(hooked) == 1 and len(hooked[0]) == 1

    saved = db.scalars(select(Article)).all()
    assert len(saved) == 1
    assert saved[0].url == "https://example.com/markets"
    assert saved[0].ml_label == "credible"
    assert saved[0].ml_credibility_score == pytest.approx(0.72)


def test_parse_content_encoded_and_build_prediction_text() -> None:
    entries = parse_feed(RSS_CONTENT_ENCODED_FIXTURE, "https://example.com/rss.xml")
    assert len(entries) == 1
    assert entries[0]["summary"] == "Short 1-line summary."
    assert entries[0]["full_text"] is not None
    assert "content:encoded" in entries[0]["full_text"]

    pred_text = build_prediction_text(
        "Deal Reached",
        entries[0]["summary"],
        entries[0]["full_text"],
    )
    assert pred_text.startswith("Deal Reached. ")
    assert "content:encoded" in pred_text


def test_image_check_heuristics_and_header_parser() -> None:
    import struct
    from app.scraper.image_check import inspect_image_url_heuristics, parse_image_metadata

    missing = inspect_image_url_heuristics(None)
    assert missing["status"] == "missing"

    placeholder = inspect_image_url_heuristics(
        "https://politifact.com/wp-content/themes/politifact-wp/assets/img/flat-meter-false.jpg"
    )
    assert placeholder["status"] == "placeholder_graphic"
    assert placeholder["is_generic_placeholder"] is True

    fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", 800, 450)
    assert parse_image_metadata(fake_png) == ("png", 800, 450)
