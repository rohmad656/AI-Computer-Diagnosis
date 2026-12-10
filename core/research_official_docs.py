"""Official documentation provider dengan domain allowlist dan keamanan SSRF.

Security hardening:
- Redirect handler dengan validasi allowlist dan DNS per hop, lalu fallback ke urllib automatic redirect
- Pre-flight DNS validation dengan keterbatasan tanpa IP pinning
- PII detection and redaction in queries
- Combined timeout handling (connect + read, max 30s)
- SSRF protection dengan validasi IP dan validasi URL ketat
"""

from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import ssl
import urllib.parse
import urllib.request
import urllib.error
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

from core.research_provider import (
    ResearchProvider,
    ResearchResult,
    ResearchResultStatus,
    SearchResultItem,
)


OFFICIAL_DOMAINS: tuple[str, ...] = (
    "learn.microsoft.com",
    "support.microsoft.com",
)

MAX_RESPONSE_SIZE = 1_048_576
MAX_SNIPPET_LENGTH = 500
MAX_RESULTS = 5
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 10
MAX_REDIRECTS = 3
USER_AGENT = "AI-Computer-Diagnosis/1.0 (Research; +https://github.com/rohmad656/AI-Computer-Diagnosis)"


_ALLOWED_CONTENT_TYPES = (
    "text/html",
    "application/xhtml+xml",
    "application/json",
)


# PII detection patterns
_PII_PATTERNS = (
    # Serial numbers: SN followed by alphanumeric
    (re.compile(r"\b(SN|sn|Serial|serial)[\s:\-]*([A-Z0-9]{8,})\b", re.IGNORECASE), " [SERIAL] "),
    # Email addresses
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"), " [EMAIL] "),
    # Phone numbers (Indonesian format)
    (re.compile(r"\b(\+62|62|0)8[1-9][0-9]{7,9}\b"), " [PHONE] "),
    # Windows paths
    (re.compile(r"[A-Za-z]:\\[^\s]*"), " [WINPATH] "),
    # Unix paths
    (re.compile(r"/(home|root|etc|var|usr|opt|tmp|boot|mnt|media|srv|lib|bin|sbin|dev|proc|sys|run)/[^\s]*"), " [UNIXPATH] "),
    # Tokens/credentials
    (re.compile(r"\b(api[_\-]?key|token|secret|password|credential)[\s:\-]*([A-Za-z0-9_\-]{16,})\b", re.IGNORECASE), " \\1=[REDACTED] "),
    # UUIDs
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE), " [UUID] "),
)


class _HTMLStripper(HTMLParser):
    """Strip HTML tags and return clean text."""

    def __init__(self) -> None:
        super().__init__()
        self._text_parts: list[str] = []
        self._ignore = False
        self._ignore_tags = {"script", "style", "nav", "header", "footer", "aside", "form", "noscript"}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._ignore_tags:
            self._ignore = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._ignore_tags:
            self._ignore = False

    def handle_data(self, data: str) -> None:
        if not self._ignore:
            self._text_parts.append(data)

    def get_text(self) -> str:
        text = " ".join(self._text_parts)
        text = re.sub(r"\s+", " ", text)
        return html.unescape(text).strip()


def _strip_html(html_text: str) -> str:
    stripper = _HTMLStripper()
    stripper.feed(html_text)
    return stripper.get_text()


def _normalize_query(query: str) -> str:
    """Normalisasi, sanitasi, dan redaksi PII pada query pencarian."""
    q = query.strip()
    q = re.sub(r"\s+", " ", q)
    
    # Redact PII patterns
    for pattern, replacement in _PII_PATTERNS:
        q = pattern.sub(replacement, q)
    
    # Remove remaining special characters (keep word chars, spaces, basic punctuation, brackets, and parentheses)
    q = re.sub(r"[^\w\s\-\.\,\:\;\[\]\(\)]", "", q)
    
    # Clean up extra spaces around brackets
    q = re.sub(r"\s+\[", "[", q)
    q = re.sub(r"\]\s+", "]", q)
    q = re.sub(r"\s+", " ", q)
    
    if len(q) > 200:
        q = q[:200]
    return q.strip()


def _is_private_ip(ip_str: str) -> bool:
    """Cek apakah IP termasuk private, loopback, link-local, multicast, reserved."""
    try:
        ip = ipaddress.ip_address(ip_str)
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )
    except ValueError:
        return False


def _resolve_hostname_safe(hostname: str) -> list[str]:
    """Resolusi hostname dengan penolakan IP private/internal."""
    try:
        addrs = socket.getaddrinfo(hostname, 443, socket.AF_UNSPEC, socket.SOCK_STREAM)
        ips = [addr[4][0] for addr in addrs]
        for ip in ips:
            if _is_private_ip(ip):
                raise ValueError(f"Resolusi hostname mengarah ke IP internal: {ip}")
        return ips
    except socket.gaierror as e:
        raise ValueError(f"Gagal resolusi DNS: {e}")


def _validate_url(url: str) -> tuple[bool, str]:
    """Validasi ketat URL: HTTPS, allowlist, no credentials, no IP, no internal."""
    try:
        parsed = urlparse(url)
    except Exception as e:
        return False, f"URL tidak valid: {e}"

    if parsed.scheme != "https":
        return False, "Hanya skema HTTPS yang diperbolehkan"

    if parsed.username or parsed.password:
        return False, "URL mengandung kredensial"

    hostname = parsed.hostname or ""
    if not hostname:
        return False, "URL tidak memiliki hostname"

    # Tolak IP literal
    try:
        ipaddress.ip_address(hostname)
        return False, "Hostname berupa IP literal tidak diperbolehkan"
    except ValueError:
        pass

    # Exact match allowlist (bukan substring)
    if hostname not in OFFICIAL_DOMAINS:
        return False, f"Domain tidak diizinkan: {hostname}"

    # Cek IP internal via DNS
    try:
        _resolve_hostname_safe(hostname)
    except ValueError as e:
        return False, str(e)

    # Port harus default atau 443
    port = parsed.port
    if port is not None and port != 443:
        return False, f"Port {port} tidak diizinkan, gunakan 443"

    # Batasi panjang URL
    if len(url) > 2048:
        return False, "URL terlalu panjang"

    return True, ""


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler yang memvalidasi setiap redirect secara manual."""

    def __init__(self, max_redirects: int = MAX_REDIRECTS) -> None:
        super().__init__()
        self.max_redirects = max_redirects
        self.redirect_count = 0
        self.visited_urls: set[str] = set()

    def http_error_302(self, req, fp, code, msg, headers):
        return self._handle_redirect(req, fp, code, msg, headers)

    def http_error_301(self, req, fp, code, msg, headers):
        return self._handle_redirect(req, fp, code, msg, headers)

    def http_error_303(self, req, fp, code, msg, headers):
        return self._handle_redirect(req, fp, code, msg, headers)

    def http_error_307(self, req, fp, code, msg, headers):
        return self._handle_redirect(req, fp, code, msg, headers)

    def http_error_308(self, req, fp, code, msg, headers):
        return self._handle_redirect(req, fp, code, msg, headers)

    def _handle_redirect(self, req, fp, code, msg, headers):
        self.redirect_count += 1
        if self.redirect_count > self.max_redirects:
            raise urllib.error.HTTPError(
                req.full_url, code, f"Terlalu banyak redirect (max {self.max_redirects})", headers, fp
            )

        location = headers.get("Location") or headers.get("location")
        if not location:
            raise urllib.error.HTTPError(
                req.full_url, code, "Redirect tanpa header Location", headers, fp
            )

        # Resolve relative URL
        redirect_url = urllib.parse.urljoin(req.full_url, location)
        
        # Validasi URL redirect
        ok, msg = _validate_url(redirect_url)
        if not ok:
            raise urllib.error.HTTPError(
                req.full_url, code, f"Redirect tidak aman: {msg}", headers, fp
            )

        # Cek redirect loop
        if redirect_url in self.visited_urls:
            raise urllib.error.HTTPError(
                req.full_url, code, "Redirect loop terdeteksi", headers, fp
            )
        self.visited_urls.add(redirect_url)

        # Buat request baru ke URL redirect
        new_req = urllib.request.Request(
            redirect_url,
            headers={"User-Agent": USER_AGENT},
            method="GET",
        )
        # Use the opener's open method directly
        return super().http_error_302(req, fp, code, msg, headers)


def _build_search_url(query: str) -> str:
    """Bangun URL pencarian untuk Microsoft Learn (site search)."""
    encoded = urllib.parse.quote(query)
    return f"https://learn.microsoft.com/search?terms={encoded}"


class OfficialDocsProvider(ResearchProvider):
    """
    Provider dokumentasi resmi dengan domain allowlist dan proteksi SSRF.

    Hanya mengizinkan domain yang eksplisit di OFFICIAL_DOMAINS.
    Default disabled untuk keamanan.
    """

    def __init__(
        self,
        name: str = "official_docs",
        enabled: bool = False,
        timeout_connect: float = CONNECT_TIMEOUT,
        timeout_read: float = READ_TIMEOUT,
    ) -> None:
        self._name = name
        self._enabled = enabled
        self._timeout_connect = timeout_connect
        self._timeout_read = timeout_read
        self._ssl_context = ssl.create_default_context()
        self._ssl_context.check_hostname = True
        self._ssl_context.verify_mode = ssl.CERT_REQUIRED

    @property
    def name(self) -> str:
        return self._name

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _fetch_html(self, url: str, total_timeout: float) -> str:
        """Fetch HTML from URL with redirect handling and validation.
        
        This method is separated to allow easy mocking in tests.
        """
        redirect_handler = _SafeRedirectHandler(max_redirects=MAX_REDIRECTS)
        opener = urllib.request.build_opener(redirect_handler, urllib.request.HTTPSHandler(context=self._ssl_context))

        # Catatan: urllib.request tidak mendukung connect/read timeout terpisah.
        # Gunakan timeout gabungan untuk keseluruhan request.
        total_timeout = min(self._timeout_connect + self._timeout_read, 30)

        req = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT},
        )
        with opener.open(req, timeout=total_timeout) as response:
            # Validasi content-type
            content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
            if content_type not in _ALLOWED_CONTENT_TYPES:
                raise ValueError(f"Content-Type tidak didukung: {content_type}")

            # Baca dengan batas ukuran
            data = response.read(MAX_RESPONSE_SIZE + 1)
            if len(data) > MAX_RESPONSE_SIZE:
                raise ValueError("Ukuran respons melebihi batas")

            html_text = data.decode("utf-8", errors="replace")
            
            # Additional size check after decoding (in case of encoding expansion)
            if len(html_text) > MAX_RESPONSE_SIZE:
                raise ValueError("Ukuran respons melebihi batas")
            
            return html_text

    def search(self, query: str) -> ResearchResult:
        if not self._enabled:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_DISABLED,
                query=query,
                provider_name=self.name,
                error_message="Provider dinonaktifkan",
            )

        normalized = _normalize_query(query)
        if not normalized:
            return ResearchResult(
                status=ResearchResultStatus.NO_RESULTS,
                query=query,
                provider_name=self.name,
                error_message="Query kosong setelah normalisasi",
            )

        url = _build_search_url(normalized)

        ok, msg = _validate_url(url)
        if not ok:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=f"Validasi URL gagal: {msg}",
            )

        total_timeout = min(self._timeout_connect + self._timeout_read, 30)

        try:
            html_text = self._fetch_html(url, total_timeout)
        except ValueError as e:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=f"Validasi gagal: {e}",
            )
        except urllib.error.HTTPError as e:
            if e.code == 429:
                return ResearchResult(
                    status=ResearchResultStatus.RATE_LIMITED,
                    query=query,
                    provider_name=self.name,
                    error_message=f"Rate limited: HTTP {e.code}",
                )
            if 400 <= e.code < 500:
                return ResearchResult(
                    status=ResearchResultStatus.PROVIDER_ERROR,
                    query=query,
                    provider_name=self.name,
                    error_message=f"HTTP client error: {e.code}",
                )
            if 500 <= e.code < 600:
                return ResearchResult(
                    status=ResearchResultStatus.PROVIDER_ERROR,
                    query=query,
                    provider_name=self.name,
                    error_message=f"HTTP server error: {e.code}",
                )
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=f"HTTP error: {e.code}",
            )
        except urllib.error.URLError as e:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=f"URL error: {e.reason}",
            )
        except socket.timeout:
            return ResearchResult(
                status=ResearchResultStatus.TIMEOUT,
                query=query,
                provider_name=self.name,
                error_message="Koneksi timeout",
            )
        except ssl.SSLError as e:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=f"SSL error: {e}",
            )
        except ValueError as e:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=f"Validasi gagal: {e}",
            )
        except Exception as e:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=f"Error tidak terduga: {type(e).__name__}",
            )

        # Additional size check for mocked responses
        if len(html_text) > MAX_RESPONSE_SIZE:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message="Ukuran respons melebihi batas",
            )

        # Parse HTML untuk ekstraksi hasil
        results = self._parse_search_results(html_text, normalized)
        if not results:
            return ResearchResult(
                status=ResearchResultStatus.NO_RESULTS,
                query=query,
                provider_name=self.name,
                error_message="Tidak ada hasil yang diekstrak",
            )

        return ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query=query,
            provider_name=self.name,
            results=results[:MAX_RESULTS],
        )

    def _parse_search_results(self, html_text: str, query: str) -> list[SearchResultItem]:
        """Ekstrak hasil pencarian dari HTML Microsoft Learn."""
        results: list[SearchResultItem] = []

        # Coba pola JSON-LD / structured data dulu
        json_ld_matches = re.findall(
            r'<script type="application/ld\+json">(.*?)</script>',
            html_text,
            re.DOTALL,
        )
        for match in json_ld_matches:
            try:
                data = json.loads(match)
                extracted = self._extract_from_json_ld(data)
                results.extend(extracted)
                if len(results) >= MAX_RESULTS:
                    break
            except json.JSONDecodeError:
                continue

        # Fallback: regex untuk link hasil pencarian Microsoft Learn
        if len(results) < MAX_RESULTS:
            # Pola umum untuk hasil pencarian Learn
            link_pattern = re.compile(
                r'<a[^>]+href="(/[^"]+)"[^>]*>\s*<h[234][^>]*>\s*([^<]+)\s*</h[234]',
                re.IGNORECASE,
            )
            for match in link_pattern.finditer(html_text):
                href, title = match.groups()
                if not href.startswith("/"):
                    continue
                full_url = f"https://learn.microsoft.com{href}"
                ok, _ = _validate_url(full_url)
                if not ok:
                    continue
                clean_title = html.unescape(title.strip())
                if len(clean_title) < 5:
                    continue
                results.append(SearchResultItem(
                    title=clean_title,
                    url=full_url,
                    snippet=f"Hasil pencarian untuk: {query}",
                    source_name="Microsoft Learn",
                    source_type="official",
                ))
                if len(results) >= MAX_RESULTS:
                    break

        # Fallback: meta description / snippet dari halaman
        if len(results) < MAX_RESULTS:
            meta_desc = re.search(
                r'<meta name="description" content="([^"]+)"',
                html_text,
                re.IGNORECASE,
            )
            if meta_desc:
                results.append(SearchResultItem(
                    title=f"Microsoft Learn: {query}",
                    url=f"https://learn.microsoft.com/search?terms={urllib.parse.quote(query)}",
                    snippet=_strip_html(meta_desc.group(1))[:MAX_SNIPPET_LENGTH],
                    source_name="Microsoft Learn",
                    source_type="official",
                ))

        return results[:MAX_RESULTS]

    def _extract_from_json_ld(self, data: Any) -> list[SearchResultItem]:
        """Ekstrak SearchResultItem dari JSON-LD structured data."""
        results: list[SearchResultItem] = []

        def walk(obj: Any) -> None:
            if isinstance(obj, dict):
                if obj.get("@type") in ("WebPage", "Article", "SearchResultsPage"):
                    title = obj.get("name") or obj.get("headline")
                    url = obj.get("url")
                    desc = obj.get("description")
                    if title and url:
                        ok, _ = _validate_url(url)
                        if ok:
                            results.append(SearchResultItem(
                                title=html.unescape(str(title)).strip()[:200],
                                url=url,
                                snippet=_strip_html(str(desc))[:MAX_SNIPPET_LENGTH] if desc else "",
                                source_name="Microsoft Learn",
                                source_type="official",
                            ))
                for v in obj.values():
                    walk(v)
            elif isinstance(obj, list):
                for item in obj:
                    walk(item)

        walk(data)
        return results


def create_official_docs_provider(
    enabled: bool = False,
    timeout_connect: float = CONNECT_TIMEOUT,
    timeout_read: float = READ_TIMEOUT,
) -> OfficialDocsProvider:
    """Factory function untuk membuat OfficialDocsProvider."""
    return OfficialDocsProvider(
        name="official_docs",
        enabled=enabled,
        timeout_connect=timeout_connect,
        timeout_read=timeout_read,
    )
