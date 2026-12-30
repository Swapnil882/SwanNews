"""Lightweight SSRF-safe image metadata inspection for scraped news articles.

Pure Python stdlib (no Pillow required): validates image URLs, detects common
publisher placeholder graphics, parses dimensions from PNG/GIF/JPEG/WEBP headers,
and computes a SHA-256 hash so recycled/duplicate images across articles can be
flagged during analysis.
"""

from __future__ import annotations

import hashlib
import struct
from typing import Any
from urllib.parse import urlsplit

from app.scraper.fetcher import FetchError, SSRFError, fetch_url

_GENERIC_PLACEHOLDER_PATTERNS = (
    "flat-meter-",
    "default-og",
    "og-default",
    "placeholder",
    "fallback",
    "logo-default",
    "site_logo",
)

_MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB


def _parse_png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    return None


def _parse_gif_size(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 10 and data[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", data[6:10])
        return int(w), int(h)
    return None


def _parse_jpeg_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    idx = 2
    size = len(data)
    while idx + 4 <= size:
        if data[idx] != 0xFF:
            idx += 1
            continue
        while idx < size and data[idx] == 0xFF:
            idx += 1
        if idx >= size:
            break
        marker = data[idx]
        idx += 1
        if marker in (0xD8, 0xD9):
            continue
        if idx + 2 > size:
            break
        seg_len = struct.unpack(">H", data[idx : idx + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if idx + 7 <= size:
                h, w = struct.unpack(">HH", data[idx + 3 : idx + 7])
                return int(w), int(h)
            break
        if seg_len < 2:
            break
        idx += seg_len
    return None


def _parse_webp_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk_type = data[12:16]
    if chunk_type == b"VP8X" and len(data) >= 30:
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk_type == b"VP8L" and len(data) >= 25:
        bits = int.from_bytes(data[21:25], "little")
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return w, h
    if chunk_type == b"VP8 " and len(data) >= 30:
        w, h = struct.unpack("<HH", data[26:30])
        return int(w & 0x3FFF), int(h & 0x3FFF)
    return None


def parse_image_metadata(data: bytes) -> tuple[str | None, int | None, int | None]:
    """Return `(format, width, height)` from raw image header bytes without Pillow."""
    if not data:
        return None, None, None
    if (size := _parse_png_size(data)) is not None:
        return "png", size[0], size[1]
    if (size := _parse_gif_size(data)) is not None:
        return "gif", size[0], size[1]
    if (size := _parse_jpeg_size(data)) is not None:
        return "jpeg", size[0], size[1]
    if (size := _parse_webp_size(data)) is not None:
        return "webp", size[0], size[1]
    return None, None, None


def inspect_image_url_heuristics(image_url: str | None) -> dict[str, Any]:
    """Fast zero-network inspection of an article's thumbnail URL."""
    if not image_url or not image_url.strip():
        return {
            "url": None,
            "status": "missing",
            "is_https": False,
            "host": None,
            "is_generic_placeholder": False,
            "notes": ["No thumbnail image URL was provided by the feed or article."],
        }

    parsed = urlsplit(image_url.strip())
    host = (parsed.hostname or "").lower() or None
    lower_path = parsed.path.lower()
    is_https = parsed.scheme.lower() == "https"
    is_placeholder = any(pat in lower_path for pat in _GENERIC_PLACEHOLDER_PATTERNS)

    notes: list[str] = []
    if not is_https:
        notes.append("Image URL uses non-HTTPS transport.")
    if is_placeholder:
        notes.append("Image URL matches a common publisher graphic/placeholder pattern rather than a unique photo.")

    return {
        "url": image_url.strip(),
        "status": "placeholder_graphic" if is_placeholder else "present",
        "is_https": is_https,
        "host": host,
        "is_generic_placeholder": is_placeholder,
        "notes": notes,
    }


async def inspect_image_live(image_url: str | None, timeout: float = 6.0) -> dict[str, Any]:
    """SSRF-safe fetch + header dimension/format parsing + SHA-256 hash for an image URL."""
    base = inspect_image_url_heuristics(image_url)
    if base["status"] == "missing" or not base["url"]:
        return base

    try:
        data, final_url, content_type = await fetch_url(
            base["url"],
            timeout=timeout,
            max_bytes=_MAX_IMAGE_BYTES,
            accept="image/avif,image/webp,image/png,image/jpeg,image/gif,*/*;q=0.5",
        )
    except (SSRFError, FetchError) as exc:
        base["status"] = "unreachable"
        base["notes"].append(f"Image could not be fetched ({exc}).")
        return base

    fmt, width, height = parse_image_metadata(data)
    digest = hashlib.sha256(data).hexdigest()
    low_res = bool(width and height and (width < 300 or height < 180))
    if low_res:
        base["notes"].append(f"Low-resolution thumbnail ({width}x{height}px).")

    base.update(
        {
            "url": final_url,
            "content_type": content_type.split(";")[0].strip() if content_type else None,
            "format": fmt,
            "width": width,
            "height": height,
            "size_bytes": len(data),
            "sha256": digest,
            "low_resolution": low_res,
            "status": "placeholder_graphic" if base["is_generic_placeholder"] else "ok",
        }
    )
    return base
