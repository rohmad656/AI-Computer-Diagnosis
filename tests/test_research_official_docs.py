"""Test OfficialDocsProvider dengan fake transport, tidak akses internet."""

from __future__ import annotations

import json
import socket
import ssl
import urllib.error
from unittest.mock import patch, MagicMock

from core.research_official_docs import (
    OfficialDocsProvider,
    create_official_docs_provider,
    _normalize_query,
    _validate_url,
    _is_private_ip,
    _build_search_url,
    _strip_html,
    _HTMLStripper,
    _SafeRedirectHandler,
)
from core.research_provider import (
    ResearchResult,
    ResearchResultStatus,
    ResearchProvider,
)
import pytest


class TestURLValidation:
    """Test validasi URL ketat."""

    def test_https_allowed(self):
        ok, msg = _validate_url("https://learn.microsoft.com/search?q=test")
        assert ok is True

    def test_http_rejected(self):
        ok, msg = _validate_url("http://learn.microsoft.com/search?q=test")
        assert ok is False

    def test_allowed_domain_accepted(self):
        ok, msg = _validate_url("https://learn.microsoft.com/path")
        assert ok is True
        ok, msg = _validate_url("https://support.microsoft.com/path")
        assert ok is True

    def test_disallowed_domain_rejected(self):
        ok, msg = _validate_url("https://evil.com/path")
        assert ok is False
        assert "diizinkan" in msg

    def test_subdomain_spoof_rejected(self):
        ok, msg = _validate_url("https://learn.microsoft.com.evil.com/path")
        assert ok is False

    def test_ip_literal_rejected(self):
        ok, msg = _validate_url("https://192.168.1.1/path")
        assert ok is False

    def test_credentials_rejected(self):
        ok, msg = _validate_url("https://user:pass@learn.microsoft.com/path")
        assert ok is False

    def test_non_standard_port_rejected(self):
        ok, msg = _validate_url("https://learn.microsoft.com:8443/path")
        assert ok is False

    def test_long_url_rejected(self):
        long_url = "https://learn.microsoft.com/" + "a" * 3000
        ok, msg = _validate_url(long_url)
        assert ok is False


class TestIPValidation:
    """Test deteksi IP private/internal."""

    def test_loopback_rejected(self):
        assert _is_private_ip("127.0.0.1") is True
        assert _is_private_ip("::1") is True

    def test_private_ipv4_rejected(self):
        assert _is_private_ip("10.0.0.1") is True
        assert _is_private_ip("192.168.1.1") is True
        assert _is_private_ip("172.16.0.1") is True

    def test_link_local_rejected(self):
        assert _is_private_ip("169.254.0.1") is True

    def test_multicast_rejected(self):
        assert _is_private_ip("224.0.0.1") is True

    def test_public_ip_accepted(self):
        assert _is_private_ip("8.8.8.8") is False
        assert _is_private_ip("1.1.1.1") is False


class TestQueryNormalization:
    """Test normalisasi dan sanitasi query."""

    def test_basic_normalization(self):
        assert _normalize_query("  laptop   panas  ") == "laptop panas"

    def test_special_chars_removed(self):
        assert _normalize_query("laptop<script>alert(1)</script>") == "laptopscriptalert(1)script"

    def test_length_limit(self):
        long = "a" * 300
        result = _normalize_query(long)
        assert len(result) == 200

    def test_empty_query(self):
        assert _normalize_query("") == ""
        assert _normalize_query("   ") == ""


class TestSearchURL:
    """Test pembuatan URL pencarian."""

    def test_build_search_url(self):
        url = _build_search_url("laptop panas")
        assert url.startswith("https://learn.microsoft.com/search?terms=")
        assert "laptop%20panas" in url


class TestHTMLStripping:
    """Test stripping HTML."""

    def test_basic_strip(self):
        html_text = "<p>Hello <b>World</b></p>"
        assert _strip_html(html_text) == "Hello World"

    def test_script_style_removed(self):
        html_text = "<script>alert(1)</script><p>Safe</p><style>body{}</style>"
        assert "alert" not in _strip_html(html_text)
        assert "Safe" in _strip_html(html_text)

    def test_entities_unescaped(self):
        html_text = "&lt;b&gt;Bold&lt;/b&gt;"
        assert _strip_html(html_text) == "<b>Bold</b>"

    def test_nested_ignored(self):
        html_text = "<nav><p>Nav content</p></nav><p>Main</p>"
        result = _strip_html(html_text)
        assert "Nav content" not in result
        assert "Main" in result


class TestProviderInterface:
    """Test kontrak interface ResearchProvider."""

    def test_implements_abstract_methods(self):
        provider = OfficialDocsProvider(enabled=False)
        assert hasattr(provider, "name")
        assert hasattr(provider, "enabled")
        assert hasattr(provider, "search")
        assert isinstance(provider, ResearchProvider)

    def test_name_property(self):
        provider = OfficialDocsProvider()
        assert provider.name == "official_docs"

    def test_enabled_default_false(self):
        provider = OfficialDocsProvider()
        assert provider.enabled is False

    def test_can_enable(self):
        provider = OfficialDocsProvider(enabled=True)
        assert provider.enabled is True


class TestProviderDisabled:
    """Test provider yang dinonaktifkan."""

    def test_disabled_returns_provider_disabled(self):
        provider = OfficialDocsProvider(enabled=False)
        result = provider.search("test query")
        assert result.status == ResearchResultStatus.PROVIDER_DISABLED
        assert "dinonaktifkan" in result.error_message


class TestMockHTTPResponses:
    """Test dengan mock HTTP responses - mock internal _fetch_html method."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_success_with_html_results(self, mock_fetch):
        mock_fetch.return_value = """
        <html>
            <script type="application/ld+json">
            {"@type": "WebPage", "name": "Troubleshooting overheating", "url": "https://learn.microsoft.com/troubleshoot-overheating", "description": "Steps to fix overheating"}
            </script>
        </html>
        """
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("overheating laptop")
        assert result.status == ResearchResultStatus.SUCCESS
        assert len(result.results) >= 1
        assert "overheating" in result.results[0].title.lower()
        assert result.results[0].url.startswith("https://learn.microsoft.com")

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_fallback_html_parsing(self, mock_fetch):
        mock_fetch.return_value = """
        <html>
            <a href="/troubleshoot-overheating"><h3>Troubleshooting overheating</h3></a>
            <a href="/fix-freeze"><h3>Fix random freeze</h3></a>
        </html>
        """
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("overheating freeze")
        assert result.status == ResearchResultStatus.SUCCESS
        assert len(result.results) >= 1

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_empty_results_returns_no_results(self, mock_fetch):
        mock_fetch.return_value = "<html><body>No results found</body></html>"
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("nonexistentquery12345")
        assert result.status == ResearchResultStatus.NO_RESULTS

    def test_http_429_rate_limited(self):
        import urllib.error
        with patch.object(OfficialDocsProvider, '_fetch_html', side_effect=urllib.error.HTTPError("url", 429, "Too Many Requests", {}, None)):
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.RATE_LIMITED

    def test_http_404_client_error(self):
        import urllib.error
        with patch.object(OfficialDocsProvider, '_fetch_html', side_effect=urllib.error.HTTPError("url", 404, "Not Found", {}, None)):
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "client error" in result.error_message.lower()

    def test_http_500_server_error(self):
        import urllib.error
        with patch.object(OfficialDocsProvider, '_fetch_html', side_effect=urllib.error.HTTPError("url", 500, "Internal Server Error", {}, None)):
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "server error" in result.error_message.lower()

    def test_timeout_returns_timeout(self):
        import socket
        with patch.object(OfficialDocsProvider, '_fetch_html', side_effect=socket.timeout()):
            provider = OfficialDocsProvider(enabled=True, timeout_connect=0.001, timeout_read=0.001)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.TIMEOUT

    def test_dns_error_handled(self):
        import urllib.error
        import socket
        with patch.object(OfficialDocsProvider, '_fetch_html', side_effect=urllib.error.URLError(socket.gaierror("Name or service not known"))):
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR

    def test_ssl_error_handled(self):
        import ssl
        with patch.object(OfficialDocsProvider, '_fetch_html', side_effect=ssl.SSLError("Certificate verify failed")):
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR

    def test_large_response_rejected(self):
        with patch.object(OfficialDocsProvider, '_fetch_html', return_value="<html>" + "x" * 2_000_000 + "</html>"):
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "melebihi batas" in result.error_message

    def test_unsupported_content_type_rejected(self):
        with patch.object(OfficialDocsProvider, '_fetch_html', side_effect=ValueError("Content-Type tidak didukung: application/octet-stream")):
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "tidak didukung" in result.error_message


class TestResultLimits:
    """Test batas hasil dan snippet."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_max_results_enforced(self, mock_fetch):
        html = """
        <html>
            <script type="application/ld+json">
            [
                {"@type": "WebPage", "name": "Page 1", "url": "https://learn.microsoft.com/1", "description": "Desc 1"},
                {"@type": "WebPage", "name": "Page 2", "url": "https://learn.microsoft.com/2", "description": "Desc 2"},
                {"@type": "WebPage", "name": "Page 3", "url": "https://learn.microsoft.com/3", "description": "Desc 3"},
                {"@type": "WebPage", "name": "Page 4", "url": "https://learn.microsoft.com/4", "description": "Desc 4"},
                {"@type": "WebPage", "name": "Page 5", "url": "https://learn.microsoft.com/5", "description": "Desc 5"},
                {"@type": "WebPage", "name": "Page 6", "url": "https://learn.microsoft.com/6", "description": "Desc 6"}
            ]
            </script>
        </html>
        """
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert len(result.results) <= 5

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_snippet_length_limited(self, mock_fetch):
        long_desc = "x" * 1000
        html = f"""
        <html>
            <script type="application/ld+json">
            {{"@type": "WebPage", "name": "Test", "url": "https://learn.microsoft.com/test", "description": "{long_desc}"}}
            </script>
        </html>
        """
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.results:
            assert len(result.results[0].snippet) <= 500


class TestIsolation:
    """Test isolasi dari state diagnosis dan KB."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_provider_no_diagnosis_fields(self, mock_fetch):
        html = """
        <html>
            <script type="application/ld+json">
            {"@type": "WebPage", "name": "Test", "url": "https://learn.microsoft.com/test", "description": "Desc"}
            </script>
        </html>
        """
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        # Hasil tidak boleh memiliki field diagnosis/UCS
        assert not hasattr(result, "is_diagnosis")
        assert not hasattr(result, "ucs_eligible")
        assert not hasattr(result, "supporting_evidence")
        assert not hasattr(result, "contradicting_evidence")

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_provider_no_kb_mutation(self, mock_fetch):
        from core.knowledge_base import load_symptoms
        before = {s["id"] for s in load_symptoms()["symptoms"]}

        html = """
        <html>
            <script type="application/ld+json">
            {"@type": "WebPage", "name": "Test", "url": "https://learn.microsoft.com/test", "description": "Desc"}
            </script>
        </html>
        """
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        provider.search("test")

        after = {s["id"] for s in load_symptoms()["symptoms"]}
        assert before == after


class TestFactoryFunction:
    """Test factory function."""

    def test_create_official_docs_provider(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.name == "official_docs"
        assert provider.enabled is True

    def test_create_with_custom_timeouts(self):
        provider = create_official_docs_provider(enabled=True, timeout_connect=1.0, timeout_read=2.0)
        assert provider._timeout_connect == 1.0
        assert provider._timeout_read == 2.0


class TestNoInternetAccess:
    """Verifikasi tidak ada akses internet saat test."""

    def test_no_requests_import(self):
        # Pastikan modul tidak import requests/httpx
        import core.research_official_docs as mod
        import sys
        for attr in dir(mod):
            obj = getattr(mod, attr)
            if hasattr(obj, "__module__") and obj.__module__:
                if "requests" in obj.__module__ or "httpx" in obj.__module__:
                    pytest.fail(f"Import dari {obj.__module__} terdeteksi")


class TestSSRFProtection:
    """Test perlindungan SSRF."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_internal_ip_rejected_via_dns(self, mock_fetch):
        """DNS resolve ke IP private harus ditolak."""
        with patch("socket.getaddrinfo") as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", 443))]
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "internal" in result.error_message.lower()

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_localhost_rejected(self, mock_fetch):
        with patch("socket.getaddrinfo") as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_redirect_not_followed_automatically(self, mock_fetch):
        """urllib.request mengikuti redirect otomatis, tapi kita validasi URL akhir."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        # URL jahat di JSON-LD harus ditolak saat validasi
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_dns_private_ipv4_rejected(self, mock_fetch):
        """DNS mengembalikan IPv4 private harus ditolak."""
        with patch("socket.getaddrinfo") as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", 443))]
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "internal" in result.error_message.lower()

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_dns_ipv6_loopback_rejected(self, mock_fetch):
        """DNS mengembalikan IPv6 loopback harus ditolak."""
        with patch("socket.getaddrinfo") as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 443, 0, 0))]
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "internal" in result.error_message.lower()

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_dns_ipv6_private_rejected(self, mock_fetch):
        """DNS mengembalikan IPv6 private (ULA) harus ditolak."""
        with patch("socket.getaddrinfo") as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("fc00::1", 443, 0, 0))]
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "internal" in result.error_message.lower()

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_dns_mixed_ips_rejected(self, mock_fetch):
        """DNS mengembalikan campuran IP public dan private harus ditolak."""
        with patch("socket.getaddrinfo") as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", 443)),
            ]
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR
            assert "internal" in result.error_message.lower()

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_dns_error_handled(self, mock_fetch):
        """DNS error ditangani dengan benar."""
        with patch("socket.getaddrinfo") as mock_getaddrinfo:
            mock_getaddrinfo.side_effect = socket.gaierror("Name or service not known")
            provider = OfficialDocsProvider(enabled=True)
            result = provider.search("test")
            assert result.status == ResearchResultStatus.PROVIDER_ERROR


class TestFactoryFunction:
    """Test factory function."""

    def test_create_official_docs_provider(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.name == "official_docs"
        assert provider.enabled is True

    def test_create_with_custom_timeouts(self):
        provider = create_official_docs_provider(enabled=True, timeout_connect=1.0, timeout_read=2.0)
        assert provider._timeout_connect == 1.0
        assert provider._timeout_read == 2.0


class TestNoInternetAccess:
    """Verifikasi tidak ada akses internet saat test."""

    def test_no_requests_import(self):
        # Pastikan modul tidak import requests/httpx
        import core.research_official_docs as mod
        import sys
        for attr in dir(mod):
            obj = getattr(mod, attr)
            if hasattr(obj, "__module__") and obj.__module__:
                if "requests" in obj.__module__ or "httpx" in obj.__module__:
                    pytest.fail(f"Import dari {obj.__module__} terdeteksi")


class TestRedirectSecurity:
    """Test keamanan redirect."""

    def _mock_urlopen(self, response_data: bytes, headers: dict = None):
        mock_response = MagicMock()
        mock_response.read.return_value = response_data
        mock_response.headers = headers or {"Content-Type": "text/html"}
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        return mock_response

    @patch("urllib.request.urlopen")
    def test_redirect_not_followed_automatically(self, mock_urlopen):
        """urllib.request mengikuti redirect otomatis, tapi custom handler kita yang menangani."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_urlopen.return_value = self._mock_urlopen(html.encode())
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        # URL jahat di JSON-LD harus ditolak saat validasi
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")

    @patch("urllib.request.urlopen")
    def test_redirect_to_localhost_blocked(self, mock_urlopen):
        """Redirect ke localhost harus diblokir."""
        # Simulasi redirect ke localhost - handler redirect kita harus menolak
        from core.research_official_docs import _SafeRedirectHandler
        handler = _SafeRedirectHandler()
        # Mock request dan response untuk test handler
        mock_req = MagicMock()
        mock_req.full_url = "https://learn.microsoft.com/test"
        mock_fp = MagicMock()
        mock_headers = {"Location": "http://localhost/evil"}
        mock_code = 302
        mock_msg = "Found"
        
        # Handler harus raise HTTPError untuk redirect tidak aman
        import urllib.error
        try:
            handler.http_error_302(mock_req, mock_fp, mock_code, mock_msg, mock_headers)
            assert False, "Seharusnya raise HTTPError"
        except urllib.error.HTTPError as e:
            assert "tidak aman" in str(e).lower() or "internal" in str(e).lower()

    @patch("urllib.request.urlopen")
    def test_redirect_to_private_ip_blocked(self, mock_urlopen):
        """Redirect ke IP private harus diblokir."""
        from core.research_official_docs import _SafeRedirectHandler
        import urllib.error
        handler = _SafeRedirectHandler()
        mock_req = MagicMock()
        mock_req.full_url = "https://learn.microsoft.com/test"
        mock_fp = MagicMock()
        mock_headers = {"Location": "https://10.0.0.1/evil"}
        mock_code = 302
        mock_msg = "Found"
        
        try:
            handler.http_error_302(mock_req, mock_fp, mock_code, mock_msg, mock_headers)
            assert False, "Seharusnya raise HTTPError"
        except urllib.error.HTTPError as e:
            assert "tidak aman" in str(e).lower() or "internal" in str(e).lower()

    @patch("urllib.request.urlopen")
    def test_redirect_to_foreign_domain_blocked(self, mock_urlopen):
        """Redirect ke domain asing harus diblokir."""
        from core.research_official_docs import _SafeRedirectHandler
        import urllib.error
        handler = _SafeRedirectHandler()
        mock_req = MagicMock()
        mock_req.full_url = "https://learn.microsoft.com/test"
        mock_fp = MagicMock()
        mock_headers = {"Location": "https://example.com/evil"}
        mock_code = 302
        mock_msg = "Found"
        
        try:
            handler.http_error_302(mock_req, mock_fp, mock_code, mock_msg, mock_headers)
            assert False, "Seharusnya raise HTTPError"
        except urllib.error.HTTPError as e:
            assert "tidak aman" in str(e).lower() or "diizinkan" in str(e).lower()

    @patch("urllib.request.urlopen")
    def test_redirect_to_spoofed_domain_blocked(self, mock_urlopen):
        """Redirect ke domain mirip (spoofed) harus diblokir."""
        from core.research_official_docs import _SafeRedirectHandler
        import urllib.error
        handler = _SafeRedirectHandler()
        mock_req = MagicMock()
        mock_req.full_url = "https://learn.microsoft.com/test"
        mock_fp = MagicMock()
        mock_headers = {"Location": "https://learn.microsoft.com.evil.com/evil"}
        mock_code = 302
        mock_msg = "Found"
        
        try:
            handler.http_error_302(mock_req, mock_fp, mock_code, mock_msg, mock_headers)
            assert False, "Seharusnya raise HTTPError"
        except urllib.error.HTTPError as e:
            assert "tidak aman" in str(e).lower() or "diizinkan" in str(e).lower()

    @patch("urllib.request.urlopen")
    def test_redirect_loop_blocked(self, mock_urlopen):
        """Redirect loop harus diblokir."""
        from core.research_official_docs import _SafeRedirectHandler
        import urllib.error
        handler = _SafeRedirectHandler()
        mock_req = MagicMock()
        mock_req.full_url = "https://learn.microsoft.com/test"
        mock_fp = MagicMock()
        mock_headers = {"Location": "https://learn.microsoft.com/test"}
        mock_code = 302
        mock_msg = "Found"
        
        # First redirect - should be allowed
        try:
            handler.http_error_302(mock_req, mock_fp, mock_code, mock_msg, mock_headers)
        except urllib.error.HTTPError:
            pass
        
        # Second redirect to same URL - should be blocked as loop
        try:
            handler.http_error_302(mock_req, mock_fp, mock_code, mock_msg, mock_headers)
            assert False, "Seharusnya raise HTTPError untuk loop"
        except urllib.error.HTTPError as e:
            assert "loop" in str(e).lower()

    @patch("urllib.request.urlopen")
    def test_redirect_over_limit_blocked(self, mock_urlopen):
        """Redirect melebihi batas harus diblokir."""
        from core.research_official_docs import _SafeRedirectHandler
        import urllib.error
        handler = _SafeRedirectHandler(max_redirects=3)

        for i in range(4):
            mock_req = MagicMock()
            mock_req.full_url = f"https://learn.microsoft.com/test{i}"
            mock_fp = MagicMock()
            mock_headers = {"Location": f"https://learn.microsoft.com/test{i+1}"}
            mock_code = 302
            mock_msg = "Found"
            
            try:
                handler.http_error_302(mock_req, mock_fp, mock_code, mock_msg, mock_headers)
            except urllib.error.HTTPError as e:
                if i == 3:  # 4th redirect should fail
                    assert "terlalu banyak redirect" in str(e).lower()
                else:
                    raise

    def _mock_urlopen(self, response_data: bytes, headers: dict = None):
        mock_response = MagicMock()
        mock_response.read.return_value = response_data
        mock_response.headers = headers or {"Content-Type": "text/html"}
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        return mock_response


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized


class TestTimeoutHandling:
    """Test penanganan timeout."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_connect_timeout_handled(self, mock_fetch):
        """Timeout koneksi ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Connection timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=1, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_read_timeout_handled(self, mock_fetch):
        """Timeout pembacaan ditangani."""
        import socket
        mock_fetch.side_effect = socket.timeout("Read timed out")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=5, timeout_read=1)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_total_timeout_enforced(self, mock_fetch):
        """Timeout total diterapkan."""
        import socket
        mock_fetch.side_effect = socket.timeout("Total timeout")
        provider = OfficialDocsProvider(enabled=True, timeout_connect=10, timeout_read=10)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.TIMEOUT


class TestResponseValidation:
    """Test validasi respons."""

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_large_response_rejected(self, mock_fetch):
        """Respons melebihi batas ukuran ditolak."""
        large_html = "<html>" + "x" * 2_000_000 + "</html>"
        mock_fetch.return_value = large_html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "melebihi batas" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_unsupported_content_type_rejected(self, mock_fetch):
        """Content-Type tidak didukung ditolak."""
        mock_fetch.side_effect = ValueError("Content-Type tidak didukung: application/octet-stream")
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert "tidak didukung" in result.error_message

    @patch("core.research_official_docs.OfficialDocsProvider._fetch_html")
    def test_result_url_validated(self, mock_fetch):
        """URL hasil divalidasi sebelum ditampilkan."""
        html = '<html><script type="application/ld+json">{"@type": "WebPage", "name": "Test", "url": "https://evil.com/test", "description": "Test"}</script></html>'
        mock_fetch.return_value = html
        provider = OfficialDocsProvider(enabled=True)
        result = provider.search("test")
        if result.status == ResearchResultStatus.SUCCESS:
            for r in result.results:
                assert r.url.startswith("https://learn.microsoft.com") or r.url.startswith("https://support.microsoft.com")


class TestFactoryDisabledByDefault:
    """Test default disabled untuk keamanan."""

    def test_default_disabled(self):
        provider = create_official_docs_provider()
        assert provider.enabled is False

    def test_can_enable_explicitly(self):
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestQueryPrivacy:
    """Test normalisasi query untuk privasi."""

    def test_serial_number_not_sent(self):
        query = "Laptop SN123456789 tidak menyala"
        normalized = _normalize_query(query)
        assert "[SERIAL]" in normalized
        assert "123456789" not in normalized

    def test_email_redacted(self):
        query = "user@example.com laptop panas"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "user@example.com" not in normalized

    def test_phone_redacted(self):
        query = "081234567890 laptop tidak menyala"
        normalized = _normalize_query(query)
        assert "[PHONE]" in normalized
        assert "081234567890" not in normalized

    def test_windows_path_redacted(self):
        query = "C:\\Users\\John\\Documents\\file.txt laptop error"
        normalized = _normalize_query(query)
        assert "[WINPATH]" in normalized
        assert "C:\\Users\\John\\Documents\\file.txt" not in normalized

    def test_unix_path_redacted(self):
        query = "/home/user/.ssh/id_rsa laptop issue"
        normalized = _normalize_query(query)
        assert "[UNIXPATH]" in normalized
        assert "/home/user/.ssh/id_rsa" not in normalized

    def test_token_redacted(self):
        query = "api_key abcdef1234567890 laptop error"
        normalized = _normalize_query(query)
        assert "[REDACTED]" in normalized
        assert "abcdef1234567890" not in normalized

    def test_uuid_redacted(self):
        query = "device 550e8400-e29b-41d4-a716-446655440000 error"
        normalized = _normalize_query(query)
        assert "[UUID]" in normalized
        assert "550e8400-e29b-41d4-a716-446655440000" not in normalized

    def test_long_query_truncated(self):
        query = "a" * 300
        normalized = _normalize_query(query)
        assert len(normalized) == 200

    def test_empty_after_normalization(self):
        query = "   @#$%   "
        normalized = _normalize_query(query)
        assert normalized == ""

    def test_multiple_pii_redacted(self):
        query = "user@example.com 081234567890 SN987654321 C:\\Users\\test"
        normalized = _normalize_query(query)
        assert "[EMAIL]" in normalized
        assert "[PHONE]" in normalized
        assert "[SERIAL]" in normalized
        assert "[WINPATH]" in normalized