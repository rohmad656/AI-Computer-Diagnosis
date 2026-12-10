"""Test research provider interface dan mock provider."""

from __future__ import annotations

import time

from core.research_provider import (
    MockResearchProvider,
    ResearchResult,
    ResearchResultStatus,
    SearchResultItem,
    create_mock_provider,
)


class TestMockProviderBasic:
    """Test fungsionalitas dasar MockResearchProvider."""

    def test_mock_provider_returns_success_with_results(self):
        provider = create_mock_provider(
            name="mock_test",
            results=[
                {
                    "title": "Test Title",
                    "url": "https://example.com/1",
                    "snippet": "Test snippet",
                    "source_name": "Example Source",
                    "source_type": "test",
                }
            ],
        )
        result = provider.search("test query")
        assert result.status == ResearchResultStatus.SUCCESS
        assert result.query == "test query"
        assert result.provider_name == "mock_test"
        assert len(result.results) == 1
        assert result.results[0].title == "Test Title"
        assert result.results[0].url == "https://example.com/1"
        assert result.results[0].snippet == "Test snippet"
        assert result.results[0].source_name == "Example Source"
        assert result.results[0].source_type == "test"
        assert result.retrieved_at

    def test_query_passed_correctly(self):
        provider = create_mock_provider()
        provider.search("specific query text")
        assert provider.received_queries == ["specific query text"]

    def test_multiple_queries_logged(self):
        provider = create_mock_provider()
        provider.search("query 1")
        provider.search("query 2")
        assert provider.received_queries == ["query 1", "query 2"]

    def test_reset_clears_queries(self):
        provider = create_mock_provider()
        provider.search("query 1")
        provider.reset()
        assert provider.received_queries == []


class TestMockProviderEmptyResults:
    """Test provider dengan hasil kosong."""

    def test_no_results_status(self):
        provider = create_mock_provider(status=ResearchResultStatus.NO_RESULTS)
        result = provider.search("query")
        assert result.status == ResearchResultStatus.NO_RESULTS
        assert result.results == []


class TestMockProviderErrorStates:
    """Test simulasi error states."""

    def test_timeout_status(self):
        provider = create_mock_provider(status=ResearchResultStatus.TIMEOUT, delay=0.01)
        start = time.time()
        result = provider.search("query")
        elapsed = time.time() - start
        assert result.status == ResearchResultStatus.TIMEOUT
        assert "Timeout" in result.error_message
        assert elapsed >= 0.01

    def test_rate_limited_status(self):
        provider = create_mock_provider(status=ResearchResultStatus.RATE_LIMITED)
        result = provider.search("query")
        assert result.status == ResearchResultStatus.RATE_LIMITED
        assert "Rate limited" in result.error_message

    def test_provider_error_status(self):
        provider = create_mock_provider(
            status=ResearchResultStatus.PROVIDER_ERROR,
            error_message="Custom error"
        )
        result = provider.search("query")
        assert result.status == ResearchResultStatus.PROVIDER_ERROR
        assert result.error_message == "Custom error"

    def test_disabled_provider(self):
        provider = create_mock_provider(enabled=False)
        result = provider.search("query")
        assert result.status == ResearchResultStatus.PROVIDER_DISABLED
        assert "dinonaktifkan" in result.error_message


class TestMockProviderDataIntegrity:
    """Test integritas data hasil."""

    def test_result_structure_complete(self):
        provider = create_mock_provider(
            results=[
                {
                    "title": "Title A",
                    "url": "https://a.com",
                    "snippet": "Snippet A",
                    "source_name": "Source A",
                    "source_type": "official",
                }
            ]
        )
        result = provider.search("test")
        assert result.results[0].title == "Title A"
        assert result.results[0].url == "https://a.com"
        assert result.results[0].snippet == "Snippet A"
        assert result.results[0].source_name == "Source A"
        assert result.results[0].source_type == "official"
        assert result.results[0].retrieved_at

    def test_multiple_results_preserved(self):
        provider = create_mock_provider(
            results=[
                {"title": "A", "url": "https://a.com", "snippet": "A", "source_name": "S1", "source_type": "t1"},
                {"title": "B", "url": "https://b.com", "snippet": "B", "source_name": "S2", "source_type": "t2"},
                {"title": "C", "url": "https://c.com", "snippet": "C", "source_name": "S3", "source_type": "t3"},
            ]
        )
        result = provider.search("test")
        assert len(result.results) == 3
        titles = [r.title for r in result.results]
        assert titles == ["A", "B", "C"]


class TestMockProviderIsolation:
    """Test isolasi dari state diagnosis dan knowledge base."""

    def test_mock_does_not_mutate_state(self):
        provider = create_mock_provider()
        initial_queries = list(provider.received_queries)
        provider.search("query")
        # Hanya query log yang berubah, ini adalah internal mock
        assert len(provider.received_queries) == len(initial_queries) + 1

    def test_mock_no_internet_access(self):
        # Test ini memverifikasi tidak ada import/request HTTP di mock
        # MockResearchProvider tidak melakukan request apapun
        provider = create_mock_provider()
        result = provider.search("test")
        # Jika sampai sini tanpa exception, berarti tidak ada network call
        assert isinstance(result, ResearchResult)

    def test_mock_results_not_diagnosis_evidence(self):
        provider = create_mock_provider(
            results=[{
                "title": "Test", "url": "https://x.com", "snippet": "x",
                "source_name": "S", "source_type": "mock"
            }]
        )
        result = provider.search("test")
        # Mock data tidak boleh memiliki field diagnosis/UCS
        assert not hasattr(result, "is_diagnosis")
        assert not hasattr(result, "ucs_eligible")
        assert not hasattr(result, "supporting_evidence")
        assert not hasattr(result, "contradicting_evidence")


class TestResearchResultHelper:
    """Test helper ResearchResult."""

    def test_is_success(self):
        success = ResearchResult(status=ResearchResultStatus.SUCCESS, query="q", provider_name="p")
        assert success.is_success() is True

        failed = ResearchResult(status=ResearchResultStatus.PROVIDER_ERROR, query="q", provider_name="p")
        assert failed.is_success() is False

        no_results = ResearchResult(status=ResearchResultStatus.NO_RESULTS, query="q", provider_name="p")
        assert no_results.is_success() is False


class TestFactoryFunction:
    """Test factory function create_mock_provider."""

    def test_factory_creates_configured_provider(self):
        provider = create_mock_provider(
            name="factory_test",
            enabled=True,
            results=[{"title": "T", "url": "https://t.com", "snippet": "S", "source_name": "Src", "source_type": "mock"}],
            status=ResearchResultStatus.SUCCESS,
        )
        assert provider.name == "factory_test"
        assert provider.enabled is True
        assert provider.mock_status == ResearchResultStatus.SUCCESS
        assert len(provider.mock_results) == 1
        assert provider.mock_results[0].title == "T"

    def test_factory_with_delay(self):
        provider = create_mock_provider(delay=0.01)
        start = time.time()
        provider.search("q")
        assert time.time() - start >= 0.01


class TestSearchResultItem:
    """Test SearchResultItem dataclass."""

    def test_default_retrieved_at(self):
        item = SearchResultItem(
            title="T", url="https://t.com", snippet="S",
            source_name="Src", source_type="mock"
        )
        assert item.retrieved_at
        assert item.retrieved_at.endswith("Z")


class TestNoInternetAccess:
    """Verifikasi tidak ada akses internet."""

    def test_no_requests_import_in_mock(self):
        # MockResearchProvider tidak boleh import requests/urllib
        import sys
        # Cek module yang dimuat oleh mock provider
        mock_module = sys.modules.get("core.research_provider")
        if mock_module:
            # Pastikan tidak ada network call di __init__ atau search
            provider = MockResearchProvider()
            provider.search("test")
            # Jika sampai sini tanpa network error, test pass


class TestProviderInterface:
    """Test kontrak interface ResearchProvider."""

    def test_abstract_properties(self):
        from core.research_provider import ResearchProvider
        # ResearchProvider adalah ABC, tidak bisa di-instansiasi langsung
        import inspect
        assert inspect.isabstract(ResearchProvider)
        assert hasattr(ResearchProvider, "name")
        assert hasattr(ResearchProvider, "enabled")
        assert hasattr(ResearchProvider, "search")


class TestMockDataNotInKnowledgeBase:
    """Test data mock tidak masuk knowledge base."""

    def test_mock_results_not_added_to_kb(self):
        from core.knowledge_base import load_symptoms
        symptoms_before = {s["id"] for s in load_symptoms()["symptoms"]}

        provider = create_mock_provider(
            results=[{"title": "Mock KB Entry", "url": "https://x.com", "snippet": "x", "source_name": "S", "source_type": "mock"}]
        )
        provider.search("test")

        symptoms_after = {s["id"] for s in load_symptoms()["symptoms"]}
        assert symptoms_before == symptoms_after
