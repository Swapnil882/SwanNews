from __future__ import annotations

import calendar
import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

try:
    import feedparser  # type: ignore[import-untyped]
except ImportError:
    feedparser = None  # type: ignore[assignment]

try:
    from bs4 import BeautifulSoup  # type: ignore[import-untyped]
except ImportError:
    BeautifulSoup = None  # type: ignore[assignment]

_STRIP_TAGS = {
    "script",
    "style",
    "nav",
    "header",
    "footer",
    "aside",
    "noscript",
    "form",
    "iframe",
    "svg",
    "button",
}
_WS_RE = re.compile(r"\s+")
_IMG_SRC_RE = re.compile(r"""<img[^>]+src=["']([^"']+)["']""", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_BOILERPLATE_SUBSTRINGS = (
    "subscribed with another email?",
    "logout and login",
    "account subscription benefits",
    "institutional subscriber",
    "unlock these with subscription",
    "comments have to be in english",
    "vuukle",
)
_BOILERPLATE_SHORT_PHRASES = (
    "terms & conditions",
    "terms and conditions",
    "privacy policy",
    "all rights reserved",
)
_NPR_RESIZE_RE = re.compile(r"/resize/\d+x\d+!/", re.IGNORECASE)
_CONTINUE_READING_RE = re.compile(r"\s*(?:Continue reading\.{0,3}|Continue reading…)\s*$", re.IGNORECASE)
_PHOTO_CREDIT_RE = re.compile(r"\s*\|\s*Photo Credit\s*:[^|\n]*", re.IGNORECASE)
_BAD_IMG_PATH_SEGMENTS = {"undefined", "null"}


def _clean_summary_text(value: str | None) -> str:
    cleaned = _clean_text(value)
    if not cleaned:
        return ""
    cleaned = _PHOTO_CREDIT_RE.sub("", cleaned)
    cleaned = _CONTINUE_READING_RE.sub("", cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def _sanitize_image_url(raw: str | None, base_url: str) -> str | None:
    href = _safe_http_href(raw, base_url)
    if not href:
        return None
    parsed = urlsplit(href)
    segments = [seg.lower() for seg in parsed.path.split("/") if seg]
    if any(seg in _BAD_IMG_PATH_SEGMENTS for seg in segments):
        return None
    if "npr.brightspotcdn.com" in (parsed.hostname or "").lower():
        href = _NPR_RESIZE_RE.sub("/resize/900!/", href)
    return href


def _is_boilerplate_paragraph(text: str) -> bool:
    """Return True for obvious paywall, login, or commenting widget boilerplate."""
    lower = text.lower()
    if any(phrase in lower for phrase in _BOILERPLATE_SUBSTRINGS):
        return True
    if len(text) <= 180 and any(phrase in lower for phrase in _BOILERPLATE_SHORT_PHRASES):
        return True
    return False


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    unescaped = html_lib.unescape(value)
    no_tags = _TAG_RE.sub(" ", unescaped)
    return _WS_RE.sub(" ", no_tags).strip()


def _safe_http_href(raw: str | None, base_url: str) -> str | None:
    if not raw:
        return None
    resolved = urljoin(base_url, raw.strip())
    parsed = urlsplit(resolved)
    if parsed.scheme.lower() in {"http", "https"} and parsed.hostname:
        return resolved
    return None


def _to_naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _parse_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    text = raw.strip()
    if not text:
        return None
    # Try ISO 8601
    iso_candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return _to_naive_utc(datetime.fromisoformat(iso_candidate))
    except ValueError:
        pass
    # Try RFC 2822 / HTTP date
    try:
        return _to_naive_utc(parsedate_to_datetime(text))
    except (TypeError, ValueError):
        pass
    # Common fallback date formats
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


def _struct_time_to_dt(st: Any) -> datetime | None:
    if st is None:
        return None
    try:
        return datetime.fromtimestamp(calendar.timegm(st), tz=timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        return None


def _extract_img_from_html(snippet: str | None, base_url: str) -> str | None:
    if not snippet:
        return None
    match = _IMG_SRC_RE.search(snippet)
    if match:
        return _sanitize_image_url(match.group(1), base_url)
    return None


def _parse_feed_with_feedparser(content: bytes, feed_url: str) -> list[dict[str, Any]]:
    parsed = feedparser.parse(content)
    items: list[dict[str, Any]] = []
    for entry in parsed.get("entries", []):
        title = _clean_text(entry.get("title"))
        link = _safe_http_href(entry.get("link"), feed_url)
        if not title or not link:
            continue

        raw_summary = entry.get("summary") or entry.get("description") or ""
        content_list = entry.get("content") or []
        best_content = ""
        for content_item in content_list:
            if isinstance(content_item, dict) and content_item.get("value"):
                candidate = _clean_summary_text(str(content_item["value"]))
                if len(candidate) > len(best_content):
                    best_content = candidate
        if not raw_summary and best_content:
            raw_summary = best_content
        summary = _clean_summary_text(raw_summary)
        full_text = best_content if len(best_content) > len(summary) else None

        author = _clean_text(entry.get("author")) or None
        published_at = _struct_time_to_dt(entry.get("published_parsed")) or _struct_time_to_dt(
            entry.get("updated_parsed")
        )
        if published_at is None:
            published_at = _parse_datetime(entry.get("published") or entry.get("updated"))

        image_url: str | None = None
        for media in entry.get("media_content") or []:
            if isinstance(media, dict) and media.get("url"):
                image_url = _sanitize_image_url(media.get("url"), feed_url)
                if image_url:
                    break
        if not image_url:
            for thumb in entry.get("media_thumbnail") or []:
                if isinstance(thumb, dict) and thumb.get("url"):
                    image_url = _sanitize_image_url(thumb.get("url"), feed_url)
                    if image_url:
                        break
        if not image_url:
            for enc in entry.get("enclosures") or []:
                if isinstance(enc, dict) and enc.get("href"):
                    mime = str(enc.get("type", "")).lower()
                    if mime.startswith("image/") or not mime:
                        image_url = _sanitize_image_url(enc.get("href"), feed_url)
                        if image_url:
                            break
        if not image_url:
            image_url = _extract_img_from_html(raw_summary, feed_url)
            if not image_url and content_list and isinstance(content_list[0], dict):
                image_url = _extract_img_from_html(content_list[0].get("value"), feed_url)

        category: str | None = None
        tags = entry.get("tags") or []
        if tags and isinstance(tags[0], dict):
            category = _clean_text(tags[0].get("term")) or None
        elif entry.get("category"):
            category = _clean_text(entry.get("category")) or None

        items.append(
            {
                "title": title,
                "url": link,
                "summary": summary or None,
                "full_text": full_text,
                "author": author,
                "published_at": published_at,
                "image_url": image_url,
                "category": category,
            }
        )
    return items


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def _parse_feed_with_xml(content: bytes, feed_url: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        # Try decoding leniently
        text = content.decode("utf-8", errors="ignore").lstrip("\ufeff \t\r\n")
        try:
            root = ET.fromstring(text.encode("utf-8"))
        except ET.ParseError:
            return []

    items: list[dict[str, Any]] = []
    entries = [el for el in root.iter() if _local_name(el.tag) in {"item", "entry"}]

    for entry in entries:
        title = ""
        link: str | None = None
        raw_summary = ""
        raw_content = ""
        author: str | None = None
        published_raw: str | None = None
        image_url: str | None = None
        category: str | None = None

        for child in entry:
            name = _local_name(child.tag)
            text = (child.text or "").strip()
            if name == "title" and not title:
                title = _clean_text(text)
            elif name == "link":
                href = child.attrib.get("href")
                rel = child.attrib.get("rel", "alternate").lower()
                if href and (rel == "alternate" or not link):
                    link = _safe_http_href(href, feed_url)
                elif text and not link:
                    link = _safe_http_href(text, feed_url)
            elif name == "content" and child.attrib.get("url") and not image_url:
                image_url = _sanitize_image_url(child.attrib.get("url"), feed_url)
            elif name in {"description", "summary"}:
                if len(text) > len(raw_summary):
                    raw_summary = text
            elif name in {"content", "encoded"}:
                if len(text) > len(raw_content):
                    raw_content = text
            elif name in {"author", "creator"} and not author:
                if text:
                    author = _clean_text(text)
                else:
                    for sub in child:
                        if _local_name(sub.tag) == "name" and sub.text:
                            author = _clean_text(sub.text)
                            break
            elif name in {"pubdate", "published", "updated", "date"} and not published_raw:
                published_raw = text or None
            elif name in {"thumbnail", "enclosure"} and not image_url:
                url_attr = child.attrib.get("url") or child.attrib.get("href")
                mime = child.attrib.get("type", "").lower()
                if url_attr and (name == "thumbnail" or mime.startswith("image/") or not mime):
                    image_url = _sanitize_image_url(url_attr, feed_url)
            elif name == "category" and not category:
                cat = child.attrib.get("term") or text
                category = _clean_text(cat) or None

        if not title or not link:
            continue

        if not image_url:
            image_url = _extract_img_from_html(raw_summary or raw_content, feed_url)

        summary_clean = _clean_summary_text(raw_summary or raw_content)
        content_clean = _clean_summary_text(raw_content)
        full_text = content_clean if len(content_clean) > len(summary_clean) else None

        items.append(
            {
                "title": title,
                "url": link,
                "summary": summary_clean or None,
                "full_text": full_text,
                "author": author,
                "published_at": _parse_datetime(published_raw),
                "image_url": image_url,
                "category": category,
            }
        )
    return items


def parse_feed(content: bytes, feed_url: str) -> list[dict[str, Any]]:
    """Parse an RSS/Atom feed into normalized article metadata dicts.

    Uses `feedparser` when available and falls back to stdlib `xml.etree.ElementTree`.
    Each dict has keys: `title`, `url`, `summary`, `author`, `published_at`, `image_url`, `category`.
    """
    if not content:
        return []
    if feedparser is not None:
        items = _parse_feed_with_feedparser(content, feed_url)
        if items:
            return items
    return _parse_feed_with_xml(content, feed_url)


def _extract_json_ld_meta(raw_scripts: list[str]) -> dict[str, str]:
    meta: dict[str, str] = {}
    for raw in raw_scripts:
        if not raw or not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        candidates = data if isinstance(data, list) else [data]
        for obj in candidates:
            if not isinstance(obj, dict):
                continue
            graph = obj.get("@graph")
            if isinstance(graph, list):
                candidates.extend([item for item in graph if isinstance(item, dict)])
            if not meta.get("author"):
                author_val = obj.get("author")
                if isinstance(author_val, dict) and author_val.get("name"):
                    meta["author"] = _clean_text(str(author_val["name"]))
                elif isinstance(author_val, list) and author_val:
                    first = author_val[0]
                    if isinstance(first, dict) and first.get("name"):
                        meta["author"] = _clean_text(str(first["name"]))
                    elif isinstance(first, str):
                        meta["author"] = _clean_text(first)
                elif isinstance(author_val, str):
                    meta["author"] = _clean_text(author_val)
            if not meta.get("published_at") and obj.get("datePublished"):
                meta["published_at"] = str(obj["datePublished"])
            if not meta.get("source_name"):
                publisher = obj.get("publisher")
                if isinstance(publisher, dict) and publisher.get("name"):
                    meta["source_name"] = _clean_text(str(publisher["name"]))
    return meta


def _domain_source_name(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host or "Web Article"


def _extract_with_bs4(html: str, url: str) -> dict[str, Any]:
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        soup = BeautifulSoup(html, "html.parser")

    def _meta(attr_name: str, attr_val: str) -> str | None:
        tag = soup.find("meta", attrs={attr_name: attr_val})
        if tag and tag.get("content"):
            cleaned = _clean_text(str(tag["content"]))
            return cleaned or None
        return None

    json_ld_scripts = [
        script.string or ""
        for script in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)})
    ]
    ld_meta = _extract_json_ld_meta(json_ld_scripts)

    title = (
        _meta("property", "og:title")
        or _meta("name", "twitter:title")
        or (_clean_text(soup.h1.get_text(" ", strip=True)) if soup.h1 else "")
        or (_clean_text(soup.title.get_text(" ", strip=True)) if soup.title else "")
    )
    summary = _clean_summary_text(
        _meta("property", "og:description")
        or _meta("name", "twitter:description")
        or _meta("name", "description")
    ) or None
    author = (
        _meta("name", "author")
        or _meta("property", "article:author")
        or _meta("name", "parsely-author")
        or ld_meta.get("author")
    )
    published_raw = (
        _meta("property", "article:published_time")
        or _meta("name", "pubdate")
        or _meta("name", "publishdate")
        or _meta("name", "date")
        or ld_meta.get("published_at")
    )
    if not published_raw:
        time_tag = soup.find("time")
        if time_tag and time_tag.get("datetime"):
            published_raw = str(time_tag["datetime"])

    image_raw = _meta("property", "og:image") or _meta("name", "twitter:image")
    image_url = _sanitize_image_url(image_raw, url)
    source_name = (
        _meta("property", "og:site_name")
        or ld_meta.get("source_name")
        or _domain_source_name(url)
    )

    # Remove non-content elements before extracting readable paragraphs
    for tag in soup.find_all(_STRIP_TAGS):
        tag.decompose()

    container = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs: list[str] = []
    seen: set[str] = set()
    for p in container.find_all("p"):
        text = _clean_text(p.get_text(" ", strip=True))
        text = _WS_RE.sub(" ", _PHOTO_CREDIT_RE.sub("", text)).strip()
        if len(text) < 40 or _is_boilerplate_paragraph(text):
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        paragraphs.append(text)

    # If the chosen container had very little text, scan the whole document body
    if len(" ".join(paragraphs)) < 160 and container is not (soup.body or soup):
        for p in (soup.body or soup).find_all("p"):
            text = _clean_text(p.get_text(" ", strip=True))
            text = _WS_RE.sub(" ", _PHOTO_CREDIT_RE.sub("", text)).strip()
            if len(text) < 40 or _is_boilerplate_paragraph(text):
                continue
            key = text.lower()
            if key in seen:
                continue
            seen.add(key)
            paragraphs.append(text)

    full_text = "\n\n".join(paragraphs).strip()
    if not summary and paragraphs:
        summary = paragraphs[0][:320]

    return {
        "title": title,
        "text": full_text,
        "summary": summary,
        "author": author,
        "published_at": _parse_datetime(published_raw),
        "image_url": image_url,
        "source_name": source_name,
    }


class _FallbackHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self._in_h1 = False
        self._in_p = False
        self._in_ld_json = False
        self._buf: list[str] = []
        self.meta: dict[str, str] = {}
        self.title_parts: list[str] = []
        self.h1_parts: list[str] = []
        self.paragraphs: list[str] = []
        self.ld_scripts: list[str] = []
        self.time_datetime: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "script" and "ld+json" in attr_map.get("type", "").lower():
            self._in_ld_json = True
            self._buf = []
            return
        if t in _STRIP_TAGS:
            self._skip_depth += 1
            return
        if t == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content", "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = content
        elif t == "time" and not self.time_datetime and attr_map.get("datetime"):
            self.time_datetime = attr_map["datetime"].strip()
        elif self._skip_depth == 0:
            if t == "title":
                self._in_title = True
            elif t == "h1":
                self._in_h1 = True
            elif t == "p":
                self._in_p = True
                self._buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "script" and self._in_ld_json:
            self.ld_scripts.append("".join(self._buf))
            self._in_ld_json = False
            self._buf = []
            return
        if t in _STRIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        elif t == "h1":
            self._in_h1 = False
        elif t == "p" and self._in_p:
            self._in_p = False
            text = _clean_text("".join(self._buf))
            text = _WS_RE.sub(" ", _PHOTO_CREDIT_RE.sub("", text)).strip()
            if len(text) >= 40 and not _is_boilerplate_paragraph(text):
                self.paragraphs.append(text)
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_ld_json:
            self._buf.append(data)
            return
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h1:
            self.h1_parts.append(data)
        if self._in_p:
            self._buf.append(data)


def _extract_with_stdlib(html: str, url: str) -> dict[str, Any]:
    parser = _FallbackHTMLParser()
    parser.feed(html)
    ld_meta = _extract_json_ld_meta(parser.ld_scripts)
    seen: set[str] = set()
    unique_paragraphs: list[str] = []
    for p in parser.paragraphs:
        key = p.lower()
        if key not in seen:
            seen.add(key)
            unique_paragraphs.append(p)

    title = (
        _clean_text(parser.meta.get("og:title"))
        or _clean_text(parser.meta.get("twitter:title"))
        or _clean_text(" ".join(parser.h1_parts))
        or _clean_text(" ".join(parser.title_parts))
    )
    summary = (
        _clean_text(parser.meta.get("og:description"))
        or _clean_text(parser.meta.get("twitter:description"))
        or _clean_text(parser.meta.get("description"))
        or (unique_paragraphs[0][:320] if unique_paragraphs else None)
    )
    author = (
        _clean_text(parser.meta.get("author"))
        or _clean_text(parser.meta.get("article:author"))
        or ld_meta.get("author")
        or None
    )
    published_raw = (
        parser.meta.get("article:published_time")
        or parser.meta.get("pubdate")
        or parser.time_datetime
        or ld_meta.get("published_at")
    )
    image_url = _sanitize_image_url(
        parser.meta.get("og:image") or parser.meta.get("twitter:image"), url
    )
    source_name = (
        _clean_text(parser.meta.get("og:site_name"))
        or ld_meta.get("source_name")
        or _domain_source_name(url)
    )
    return {
        "title": title,
        "text": "\n\n".join(unique_paragraphs).strip(),
        "summary": summary or None,
        "author": author,
        "published_at": _parse_datetime(published_raw),
        "image_url": image_url,
        "source_name": source_name,
    }


def extract_article_text(html: str, url: str) -> dict[str, Any]:
    """Extract clean article body text and OpenGraph/meta fields from HTML.

    Uses `BeautifulSoup` when available and falls back to stdlib `HTMLParser`.
    """
    if not html:
        return {
            "title": "",
            "text": "",
            "summary": None,
            "author": None,
            "published_at": None,
            "image_url": None,
            "source_name": _domain_source_name(url),
        }
    if BeautifulSoup is not None:
        return _extract_with_bs4(html, url)
    return _extract_with_stdlib(html, url)
