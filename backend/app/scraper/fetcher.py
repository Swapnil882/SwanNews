from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_REDIRECTS = 3
DEFAULT_MAX_BYTES = 2 * 1024 * 1024  # 2 MB
USER_AGENT = (
    "SwanNewsBot/1.0 (+https://github.com/Fake-News-Detection; academic fake-news verifier)"
)

_BLOCKED_HOSTNAME_SUFFIXES = (
    ".localhost",
    ".local",
    ".localdomain",
    ".internal",
    ".home.arpa",
)
_BLOCKED_HOSTNAMES = {"localhost", "metadata.google.internal", "metadata"}
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")
_THIS_NETWORK = ipaddress.ip_network("0.0.0.0/8")
_BENCHMARK_NETWORK = ipaddress.ip_network("198.18.0.0/15")


class SSRFError(ValueError):
    """Raised when a target URL is disallowed by SSRF protection rules."""


class FetchError(RuntimeError):
    """Raised when fetching an allowed external URL fails or exceeds limits."""


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # Unwrap IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1)
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    ):
        return True

    if isinstance(ip_obj, ipaddress.IPv4Address):
        if ip_obj in _CGNAT_NETWORK or ip_obj in _THIS_NETWORK or ip_obj in _BENCHMARK_NETWORK:
            return True

    return False


def _validate_url_reason(url: str) -> tuple[bool, str]:
    if not url or not isinstance(url, str):
        return False, "Empty or invalid URL"

    candidate = url.strip()
    if any(ch in candidate for ch in ("\r", "\n", "\x00")):
        return False, "URL contains control characters"

    try:
        parsed = urlsplit(candidate)
    except ValueError:
        return False, "Malformed URL"

    if parsed.scheme.lower() not in {"http", "https"}:
        return False, f"Disallowed URL scheme: {parsed.scheme or 'none'}"

    if parsed.username is not None or parsed.password is not None:
        return False, "URLs with embedded credentials are not allowed"

    hostname = (parsed.hostname or "").strip().rstrip(".").lower()
    if not hostname:
        return False, "URL is missing a hostname"

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_HOSTNAME_SUFFIXES):
        return False, f"Blocked internal hostname: {hostname}"

    # Check port validity (raises ValueError for invalid ports)
    try:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    except ValueError:
        return False, "Invalid port in URL"

    # Handle literal IP addresses directly (avoiding unnecessary DNS lookup)
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_disallowed_ip(literal_ip):
            return False, f"Disallowed IP address: {literal_ip}"
        return True, ""

    # Resolve DNS and verify every returned IP address is globally routable
    try:
        addr_info = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False, f"Could not resolve hostname: {hostname}"
    except OSError:
        return False, f"DNS resolution failed for hostname: {hostname}"

    if not addr_info:
        return False, f"No IP addresses resolved for hostname: {hostname}"

    for entry in addr_info:
        sockaddr = entry[4]
        if not sockaddr:
            continue
        ip_str = sockaddr[0].split("%", 1)[0]  # strip IPv6 zone index if present
        try:
            resolved_ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return False, f"Unparseable resolved IP: {ip_str}"
        if _is_disallowed_ip(resolved_ip):
            return False, f"Hostname {hostname} resolves to disallowed IP: {resolved_ip}"

    return True, ""


def is_safe_url(url: str) -> bool:
    """Return True iff `url` is http/https, credential-free, and resolves only to public IPs."""
    ok, _reason = _validate_url_reason(url)
    return ok


def validate_url_or_raise(url: str) -> str:
    """Validate URL for SSRF safety and return the stripped URL or raise SSRFError."""
    cleaned = (url or "").strip()
    ok, reason = _validate_url_reason(cleaned)
    if not ok:
        raise SSRFError(reason)
    return cleaned


async def fetch_url(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    accept: str | None = None,
) -> tuple[bytes, str, str]:
    """Fetch a remote URL asynchronously with strict SSRF, redirect, and size checks.

    Returns `(body_bytes, final_url, content_type)`.
    """
    current_url = validate_url_or_raise(url)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": accept
        or "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html, */*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    async with httpx.AsyncClient(
        follow_redirects=False,
        timeout=httpx.Timeout(timeout),
        headers=headers,
    ) as client:
        for hop in range(max_redirects + 1):
            # Re-validate every hop (handles redirects to private/internal targets)
            current_url = validate_url_or_raise(current_url)
            try:
                async with client.stream("GET", current_url) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        if hop >= max_redirects:
                            raise FetchError(
                                f"Too many redirects (exceeded {max_redirects}) for {url}"
                            )
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError(
                                f"Redirect status {response.status_code} missing Location header"
                            )
                        next_url = urljoin(str(response.url), location)
                        current_url = validate_url_or_raise(next_url)
                        continue

                    if response.status_code >= 400:
                        raise FetchError(
                            f"HTTP {response.status_code} while fetching {current_url}"
                        )

                    content_length = response.headers.get("content-length")
                    if content_length:
                        try:
                            if int(content_length) > max_bytes:
                                raise FetchError(
                                    f"Response exceeded max size of {max_bytes} bytes"
                                )
                        except ValueError:
                            pass

                    chunks: list[bytes] = []
                    total_bytes = 0
                    async for chunk in response.aiter_bytes():
                        total_bytes += len(chunk)
                        if total_bytes > max_bytes:
                            raise FetchError(
                                f"Response body exceeded max size of {max_bytes} bytes"
                            )
                        chunks.append(chunk)

                    content_type = response.headers.get("content-type", "")
                    return b"".join(chunks), str(response.url), content_type
            except (SSRFError, FetchError):
                raise
            except httpx.TimeoutException as exc:
                raise FetchError(f"Request timed out after {timeout}s for {current_url}") from exc
            except httpx.HTTPError as exc:
                raise FetchError(f"HTTP error fetching {current_url}: {exc}") from exc

    raise FetchError(f"Failed to fetch {url} after {max_redirects} redirects")
