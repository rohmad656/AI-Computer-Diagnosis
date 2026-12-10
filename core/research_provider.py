"""Abstraksi provider riset dan mock provider untuk pengujian."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


class ResearchResultStatus:
    """Status hasil pencarian provider."""

    SUCCESS = "success"
    PROVIDER_DISABLED = "provider_disabled"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    NO_RESULTS = "no_results"
    PROVIDER_ERROR = "provider_error"


@dataclass
class SearchResultItem:
    """Satu item hasil pencarian."""

    title: str
    url: str
    snippet: str
    source_name: str
    source_type: str
    retrieved_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


@dataclass
class ResearchResult:
    """Hasil lengkap pencarian dari satu provider."""

    status: str
    query: str
    results: list[SearchResultItem] = field(default_factory=list)
    provider_name: str = ""
    retrieved_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    error_message: str = ""

    def is_success(self) -> bool:
        return self.status == ResearchResultStatus.SUCCESS


class ResearchProvider(ABC):
    """Abstract base class untuk provider riset."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Nama provider."""

    @property
    @abstractmethod
    def enabled(self) -> bool:
        """Apakah provider aktif."""

    @abstractmethod
    def search(self, query: str) -> ResearchResult:
        """
        Lakukan pencarian.

        Args:
            query: Kueri pencarian.

        Returns:
            ResearchResult dengan status, hasil, dan metadata.
        """


class MockResearchProvider(ResearchProvider):
    """
    Mock provider untuk pengujian tanpa internet.

    Konfigurasi perilaku melalui instance variable:
    - mock_results: list[SearchResultItem] untuk hasil sukses
    - mock_status: status hasil (default success)
    - mock_error_message: pesan error untuk status error
    - mock_delay: simulasi delay (detik) untuk timeout
    """

    def __init__(
        self,
        name: str = "mock",
        enabled: bool = True,
        mock_results: list[SearchResultItem] | None = None,
        mock_status: str = ResearchResultStatus.SUCCESS,
        mock_error_message: str = "",
        mock_delay: float = 0.0,
    ) -> None:
        self._name = name
        self._enabled = enabled
        self.mock_results = mock_results or []
        self.mock_status = mock_status
        self.mock_error_message = mock_error_message
        self.mock_delay = mock_delay
        self.received_queries: list[str] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def enabled(self) -> bool:
        return self._enabled

    def search(self, query: str) -> ResearchResult:
        self.received_queries.append(query)

        if not self._enabled:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_DISABLED,
                query=query,
                provider_name=self.name,
                error_message="Provider dinonaktifkan",
            )

        if self.mock_delay > 0:
            import time
            time.sleep(self.mock_delay)

        if self.mock_status == ResearchResultStatus.TIMEOUT:
            return ResearchResult(
                status=ResearchResultStatus.TIMEOUT,
                query=query,
                provider_name=self.name,
                error_message="Timeout",
            )

        if self.mock_status == ResearchResultStatus.RATE_LIMITED:
            return ResearchResult(
                status=ResearchResultStatus.RATE_LIMITED,
                query=query,
                provider_name=self.name,
                error_message="Rate limited",
            )

        if self.mock_status == ResearchResultStatus.PROVIDER_ERROR:
            return ResearchResult(
                status=ResearchResultStatus.PROVIDER_ERROR,
                query=query,
                provider_name=self.name,
                error_message=self.mock_error_message or "Provider error",
            )

        if self.mock_status == ResearchResultStatus.NO_RESULTS:
            return ResearchResult(
                status=ResearchResultStatus.NO_RESULTS,
                query=query,
                provider_name=self.name,
                results=[],
            )

        # Default: SUCCESS
        return ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query=query,
            provider_name=self.name,
            results=list(self.mock_results),
        )

    def reset(self) -> None:
        """Reset query log."""
        self.received_queries.clear()


def create_mock_provider(
    name: str = "mock",
    enabled: bool = True,
    results: list[dict[str, str]] | None = None,
    status: str = ResearchResultStatus.SUCCESS,
    error_message: str = "",
    delay: float = 0.0,
) -> MockResearchProvider:
    """
    Factory function untuk membuat MockResearchProvider dengan data fixture.

    Args:
        name: Nama provider.
        enabled: Apakah provider aktif.
        results: List of dict dengan keys: title, url, snippet, source_name, source_type.
        status: Status hasil (lihat ResearchResultStatus).
        error_message: Pesan error untuk status error.
        delay: Simulasi delay dalam detik.

    Returns:
        MockResearchProvider yang dikonfigurasi.
    """
    mock_items: list[SearchResultItem] = []
    if results:
        for r in results:
            mock_items.append(SearchResultItem(
                title=r.get("title", ""),
                url=r.get("url", ""),
                snippet=r.get("snippet", ""),
                source_name=r.get("source_name", ""),
                source_type=r.get("source_type", "mock"),
            ))

    return MockResearchProvider(
        name=name,
        enabled=enabled,
        mock_results=mock_items,
        mock_status=status,
        mock_error_message=error_message,
        mock_delay=delay,
    )
