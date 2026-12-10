"""Unit test untuk Guidance Engine dan komponen terkait."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from core.research_engine import (
    Citation,
    GuidanceEngine,
    GuidanceResult,
    create_guidance_engine,
    get_default_external_provider,
)
from core.research_models import KNOWN, PARTIAL, UNKNOWN
from core.research_official_docs import create_official_docs_provider
from core.research_provider import ResearchProvider, ResearchResult, ResearchResultStatus, SearchResultItem


class TestCitation:
    """Test Citation model."""

    def test_citation_creation(self):
        """Test pembuatan Citation dengan atribut lengkap."""
        citation = Citation(
            title="Test Title",
            source_name="Microsoft Learn",
            source_domain="learn.microsoft.com",
            url="https://learn.microsoft.com/test",
            snippet="Test snippet",
            confidence="medium",
        )
        assert citation.title == "Test Title"
        assert citation.source_name == "Microsoft Learn"
        assert citation.source_domain == "learn.microsoft.com"
        assert citation.url == "https://learn.microsoft.com/test"
        assert citation.snippet == "Test snippet"
        assert citation.confidence == "medium"

    def test_citation_as_dict(self):
        """Test serialisasi Citation ke dict."""
        citation = Citation(
            title="Test",
            source_name="Test Source",
            source_domain="test.com",
            url="https://test.com",
            snippet="snippet",
            confidence="high",
        )
        d = citation.as_dict()
        assert d["title"] == "Test"
        assert d["source_name"] == "Test Source"
        assert d["source_domain"] == "test.com"
        assert d["url"] == "https://test.com"
        assert d["snippet"] == "snippet"
        assert d["confidence"] == "high"

    def test_citation_defaults(self):
        """Test nilai default Citation."""
        citation = Citation(title="Test", source_name="Src", source_domain="test.com", url="https://test.com")
        assert citation.snippet == ""
        assert citation.confidence == "low"

    def test_citation_as_dict_contains_all_fields(self):
        """Test as_dict mengembalikan semua field."""
        citation = Citation(
            title="Test",
            source_name="Src",
            source_domain="test.com",
            url="https://test.com",
            snippet="snip",
            confidence="medium",
        )
        d = citation.as_dict()
        assert set(d.keys()) == {"title", "source_name", "source_domain", "url", "snippet", "confidence"}


class TestGuidanceResult:
    """Test GuidanceResult model."""

    def test_guidance_result_creation(self):
        """Test pembuatan GuidanceResult."""
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance
        from core.research_provider import ResearchResult

        assessment = LocalKnowledgeAssessment(
            knowledge_status=KNOWN,
            original_text="test",
        )
        offline = OfflineGuidance(summary="test", knowledge_status=KNOWN)
        research = ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query="test",
            provider_name="test",
        )
        citations = []

        result = GuidanceResult(
            knowledge_status=KNOWN,
            local_assessment=assessment,
            offline_guidance=offline,
            research_result=research,
            citations=[],
            guidance_status="known",
            explanation="test",
        )

        assert result.knowledge_status == KNOWN
        assert result.local_assessment == assessment
        assert result.offline_guidance == offline
        assert result.research_result == research
        assert result.citations == []
        assert result.guidance_status == "known"
        assert result.explanation == "test"

    def test_guidance_result_as_dict(self):
        """Test serialisasi GuidanceResult."""
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance
        from core.research_provider import ResearchResult

        assessment = LocalKnowledgeAssessment(
            knowledge_status=KNOWN,
            original_text="test",
        )
        offline = OfflineGuidance(summary="test", knowledge_status=KNOWN)
        research = ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query="test",
            provider_name="test",
        )

        result = GuidanceResult(
            knowledge_status=KNOWN,
            local_assessment=assessment,
            offline_guidance=offline,
            research_result=research,
            citations=[],
            guidance_status="known",
            explanation="test",
        )

        d = result.as_dict()
        assert d["knowledge_status"] == KNOWN
        assert d["guidance_status"] == "known"
        assert "local_assessment" in d
        assert "offline_guidance" in d
        assert "research_result" in d
        assert "citations" in d
        assert "explanation" in d


class TestGuidanceEngine:
    """Test GuidanceEngine class."""

    def _make_engine(self, provider=None):
        """Helper untuk membuat engine dengan mock data."""
        from core.knowledge_base import load_symptoms, load_diagnostic_tests

        symptoms_data = load_symptoms()
        tests_data = load_diagnostic_tests()
        symptoms = {s["id"]: s for s in symptoms_data["symptoms"]}
        categories = {c["id"]: c for c in symptoms_data["categories"]}
        tests = {t["id"]: t for t in tests_data["tests"]}

        return create_guidance_engine(symptoms, categories, tests, provider)

    def test_initialization(self):
        """Test inisialisasi GuidanceEngine."""
        engine = self._make_engine()
        assert engine.symptoms is not None
        assert engine.categories is not None
        assert engine.tests is not None
        assert engine.external_provider is None

    def test_initialization_with_provider(self):
        """Test inisialisasi dengan provider."""
        provider = create_official_docs_provider(enabled=True)
        engine = self._make_engine(provider)
        assert engine.external_provider is not None
        assert engine.external_provider.enabled is True

    def test_known_assessment_no_offline_guidance(self):
        """Assessment known tidak menghasilkan offline guidance."""
        engine = self._make_engine()
        # "komputer panas" dikenal -> overheating -> known
        result = engine.build_guidance("komputer panas", "")
        assert result.knowledge_status == KNOWN
        assert result.offline_guidance is None
        assert result.guidance_status == "known"

    def test_partial_assessment_creates_offline_guidance(self):
        """Assessment partial menghasilkan offline guidance."""
        engine = self._make_engine()
        # "layar biru" -> partial match (multiple categories)
        result = engine.build_guidance("layar biru", "")
        assert result.knowledge_status == PARTIAL
        assert result.offline_guidance is not None
        assert result.guidance_status == "partial"

    def test_unknown_assessment_creates_offline_guidance(self):
        """Assessment unknown menghasilkan offline guidance."""
        engine = self._make_engine()
        # "mesin kopi tidak menyala" tidak dikenali
        result = engine.build_guidance("mesin kopi tidak menyala", "")
        assert result.knowledge_status == UNKNOWN
        assert result.offline_guidance is not None
        assert result.guidance_status == "unknown"

    def test_external_research_disabled_by_default(self):
        """External research tidak dijalankan jika disabled."""
        engine = self._make_engine()
        result = engine.build_guidance("mesin kopi tidak menyala", "")
        assert result.research_result is None
        assert result.citations == []

    def test_external_research_enabled_calls_provider(self):
        """External research memanggil provider jika enabled."""
        provider = create_official_docs_provider(enabled=True)
        engine = self._make_engine(provider)

        with patch.object(provider, "search", return_value=ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query="test",
            provider_name="official_docs",
            results=[
                SearchResultItem(
                    title="Test",
                    url="https://learn.microsoft.com/test",
                    snippet="Test snippet",
                    source_name="Microsoft Learn",
                    source_type="official",
                )
            ],
        )) as mock_search:
            result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=True)
            mock_search.assert_called_once()
            assert result.research_result is not None
            assert result.research_result.is_success()
            assert len(result.citations) > 0

    def test_external_research_disabled_no_call(self):
        """External research disabled tidak memanggil provider."""
        provider = create_official_docs_provider(enabled=True)
        engine = self._make_engine(provider)

        with patch.object(provider, "search") as mock_search:
            result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=False)
            mock_search.assert_not_called()
            assert result.research_result is None

    def test_provider_disabled_no_research(self):
        """Provider disabled tidak menjalankan research."""
        provider = create_official_docs_provider(enabled=False)
        engine = self._make_engine(provider)

        with patch.object(provider, "search") as mock_search:
            result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=True)
            mock_search.assert_not_called()
            assert result.research_result is None

    def test_provider_error_handled_gracefully(self):
        """Provider error ditangani tanpa crash."""
        provider = create_official_docs_provider(enabled=True)
        engine = self._make_engine(provider)

        with patch.object(provider, "search", side_effect=Exception("Network error")):
            result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=True)
            assert result.research_result is None
            assert result.citations == []
            # Offline guidance tetap tersedia
            assert result.offline_guidance is not None

    def test_provider_timeout_handled(self):
        """Provider timeout ditangani."""
        import socket
        provider = create_official_docs_provider(enabled=True)
        engine = self._make_engine(provider)

        with patch.object(provider, "search", side_effect=TimeoutError("Timeout")):
            result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=True)
            assert result.research_result is None
            assert result.citations == []

    def test_citation_conversion(self):
        """SearchResultItem dikonversi ke Citation dengan benar."""
        from core.research_provider import SearchResultItem
        from core.research_official_docs import create_official_docs_provider

        provider = create_official_docs_provider(enabled=True)
        engine = self._make_engine(provider)

        with patch.object(provider, "search", return_value=ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query="test",
            provider_name="official_docs",
            results=[
                SearchResultItem(
                    title="Test Title",
                    url="https://learn.microsoft.com/test",
                    snippet="Test snippet",
                    source_name="Microsoft Learn",
                    source_type="official",
                ),
                SearchResultItem(
                    title="Test 2",
                    url="https://support.microsoft.com/test2",
                    snippet="Snippet 2",
                    source_name="Microsoft Support",
                    source_type="official",
                ),
            ],
        )):
            result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=True)
            assert len(result.citations) == 2
            assert result.citations[0].title == "Test Title"
            assert result.citations[0].source_name == "Microsoft Learn"
            assert result.citations[0].source_domain == "official"
            assert result.citations[0].confidence == "medium"
            assert result.citations[1].confidence == "medium"

    def test_citation_empty_handling(self):
        """Citation kosong ditangani dengan benar."""
        provider = create_official_docs_provider(enabled=True)
        engine = self._make_engine(provider)

        with patch.object(provider, "search", return_value=ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query="test",
            provider_name="official_docs",
            results=[],
        )):
            result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=True)
            assert result.citations == []

    def test_provider_disabled_no_crash(self):
        """Provider disabled tidak menyebabkan crash."""
        engine = self._make_engine(create_official_docs_provider(enabled=False))
        result = engine.build_guidance("mesin kopi tidak menyala", "", enable_external_research=True)
        assert result.knowledge_status == UNKNOWN
        assert result.offline_guidance is not None
        assert result.research_result is None


class TestDefaultExternalProvider:
    """Test default external provider helper."""

    def test_default_provider_disabled(self):
        """Default provider disabled secara default."""
        provider = get_default_external_provider()
        assert provider.enabled is False

    def test_explicit_enable_works(self):
        """Aktivasi eksplisit masih bekerja."""
        from core.research_official_docs import create_official_docs_provider
        provider = create_official_docs_provider(enabled=True)
        assert provider.enabled is True


class TestSessionReset:
    """Test session state reset membersihkan research state."""

    def test_research_citations_cleared_on_reset(self):
        """research_citations dibersihkan oleh clear_diagnosis_state."""
        from app import clear_diagnosis_state, DIAGNOSIS_STATE_DEFAULTS

        session = dict()
        for key, default in DIAGNOSIS_STATE_DEFAULTS.items():
            if isinstance(default, list):
                session[key] = list(default)
            elif isinstance(default, dict):
                session[key] = dict(default)
            else:
                session[key] = default

        # Isi research_citations
        session["research_citations"] = [{"title": "Test", "url": "https://test.com"}]
        session["research_assessment"] = {"knowledge_status": "unknown"}
        session["research_guidance"] = {"summary": "test"}
        session["research_status"] = "unknown"

        from app import clear_diagnosis_state
        # clear_diagnosis_state expects the full session dict, it will iterate over DIAGNOSIS_STATE_DEFAULTS
        clear_diagnosis_state(session)

        assert session["research_citations"] is None
        assert session["research_assessment"] is None
        assert session["research_guidance"] is None
        assert session["research_status"] is None


class TestCitationURLValidation:
    """Test validasi URL di render_citations."""

    def test_valid_https_learn_microsoft(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://learn.microsoft.com/troubleshoot-overheating")
        assert ok is True

    def test_valid_https_support_microsoft(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://support.microsoft.com/help/12345")
        assert ok is True

    def test_http_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("http://learn.microsoft.com/test")
        assert ok is False

    def test_invalid_domain_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://evil.com/test")
        assert ok is False

    def test_subdomain_spoof_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://learn.microsoft.com.evil.com/path")
        assert ok is False

    def test_ip_literal_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://192.168.1.1/path")
        assert ok is False

    def test_credentials_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://user:pass@learn.microsoft.com/path")
        assert ok is False

    def test_non_standard_port_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://learn.microsoft.com:8443/path")
        assert ok is False

    def test_javascript_url_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("javascript:alert(1)")
        assert ok is False

    def test_data_url_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("data:text/html,test")
        assert ok is False

    def test_malformed_url_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("not-a-url")
        assert ok is False


class TestIsolation:
    """Test isolasi research dari UCS."""

    def test_guidance_result_no_ucs_fields(self):
        from core.research_engine import GuidanceResult
        from core.research_models import LocalKnowledgeAssessment
        from core.research_provider import ResearchResult

        assessment = LocalKnowledgeAssessment(knowledge_status="known", original_text="test")
        research = ResearchResult(status="success", query="test", provider_name="test")
        result = GuidanceResult(
            knowledge_status="known",
            local_assessment=assessment,
            research_result=research,
            citations=[],
        )
        assert not hasattr(result, "is_diagnosis")
        assert not hasattr(result, "ucs_eligible")
        assert not hasattr(result, "supporting_evidence")
        assert not hasattr(result, "contradicting_evidence")

    def test_citation_no_ucs_fields(self):
        from core.research_engine import Citation
        citation = Citation(
            title="Test",
            source_name="Test",
            source_domain="test",
            url="https://test.com",
        )
        assert not hasattr(citation, "is_diagnosis")
        assert not hasattr(citation, "ucs_eligible")
        assert not hasattr(citation, "supporting_evidence")
        assert not hasattr(citation, "contradicting_evidence")


class TestCitationURLValidation:
    """Test validasi URL di render_citations."""

    def test_valid_url_renders_as_link(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://learn.microsoft.com/test")
        assert ok is True

    def test_invalid_url_not_link(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("https://evil.com/test")
        assert ok is False

    def test_javascript_url_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("javascript:alert(1)")
        assert ok is False

    def test_data_url_rejected(self):
        from core.research_official_docs import _validate_url
        ok, _ = _validate_url("data:text/html,test")
        assert ok is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])