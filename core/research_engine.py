"""Guidance Engine untuk menggabungkan assessment lokal, offline guidance, dan riset eksternal."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from core.research_models import (
    KNOWN,
    PARTIAL,
    UNKNOWN,
    LocalKnowledgeAssessment,
    OfflineGuidance,
)
from core.research_official_docs import OfficialDocsProvider, create_official_docs_provider
from core.research_provider import ResearchProvider, ResearchResult, ResearchResultStatus


@dataclass
class Citation:
    """Satu citation dari sumber eksternal."""

    title: str
    source_name: str
    source_domain: str
    url: str
    snippet: str = ""
    confidence: str = "low"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GuidanceResult:
    """Hasil gabungan dari Guidance Engine."""

    knowledge_status: str
    local_assessment: LocalKnowledgeAssessment
    offline_guidance: OfflineGuidance | None = None
    research_result: ResearchResult | None = None
    citations: list[Citation] = field(default_factory=list)
    guidance_status: str = "complete"
    explanation: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _convert_search_results_to_citations(results: list[Any]) -> list[Citation]:
    """Konversi hasil pencarian ke daftar Citation."""
    citations: list[Citation] = []
    for item in results:
        citations.append(Citation(
            title=item.title,
            source_name=item.source_name,
            source_domain=item.source_type,
            url=item.url,
            snippet=item.snippet,
            confidence="medium" if item.source_type == "official" else "low",
        ))
    return citations


class GuidanceEngine:
    """
    Guidance Engine menggabungkan:
    - Local Knowledge Assessment
    - Offline Guidance
    - External Research (Official Docs Provider)
    """

    def __init__(
        self,
        symptoms: dict[str, dict[str, Any]],
        categories: dict[str, dict[str, Any]],
        tests: dict[str, dict[str, Any]],
        external_provider: ResearchProvider | None = None,
    ) -> None:
        self.symptoms = symptoms
        self.categories = categories
        self.tests = tests
        self.external_provider = external_provider

    def build_guidance(
        self,
        text: str,
        bsod_code: str,
        enable_external_research: bool = False,
    ) -> GuidanceResult:
        """
        Bangun panduan lengkap berdasarkan deskripsi pengguna.

        Args:
            text: Deskripsi bebas dari pengguna
            bsod_code: Kode BSOD (opsional)
            enable_external_research: Apakah melakukan pencarian eksternal

        Returns:
            GuidanceResult berisi assessment, guidance, dan citations
        """
        # 1. Local Knowledge Assessment
        assessment = self._assess_local(text, bsod_code)

        # 2. Offline Guidance (untuk partial/unknown)
        offline_guidance = None
        if assessment.knowledge_status in (PARTIAL, UNKNOWN):
            from core.research_guidance import build_offline_guidance
            offline_guidance = build_offline_guidance(assessment)

        # 3. External Research (jika diaktifkan dan status partial/unknown)
        research_result = None
        citations: list[Any] = []
        if enable_external_research and self.external_provider and assessment.knowledge_status in (PARTIAL, UNKNOWN):
            research_result = self._perform_external_research(text, bsod_code)
            if research_result and research_result.is_success():
                citations = self._extract_citations(research_result)

        # Tentukan status guidance
        guidance_status = self._determine_guidance_status(assessment, research_result)
        explanation = self._build_explanation(assessment, research_result)

        return GuidanceResult(
            knowledge_status=assessment.knowledge_status,
            local_assessment=assessment,
            offline_guidance=offline_guidance,
            research_result=research_result,
            citations=citations,
            guidance_status=guidance_status,
            explanation=explanation,
        )

    def _assess_local(self, text: str, bsod_code: str) -> LocalKnowledgeAssessment:
        """Jalankan local knowledge assessment."""
        from core.research_local import assess_local_knowledge
        from core.knowledge_base import load_symptoms, load_diagnostic_tests

        symptoms_data = load_symptoms()
        tests_data = load_diagnostic_tests()
        symptoms = {s["id"]: s for s in symptoms_data["symptoms"]}
        categories = {c["id"]: c for c in load_symptoms()["categories"]}
        tests = {t["id"]: t for t in tests_data["tests"]}

        return assess_local_knowledge(text, bsod_code, symptoms, categories, tests)

    def _perform_external_research(self, text: str, bsod_code: str) -> ResearchResult | None:
        """Jalankan pencarian eksternal menggunakan provider yang tersedia."""
        if not self.external_provider or not self.external_provider.enabled:
            return None

        # Gunakan query yang sudah dinormalisasi (tanpa PII)
        from core.research_official_docs import _normalize_query
        query = _normalize_query(text)
        if not query:
            return None

        try:
            return self.external_provider.search(query)
        except Exception:
            return None

    def _extract_citations(self, research_result: ResearchResult) -> list[Citation]:
        """Ekstrak citations dari hasil riset."""
        citations = []
        for item in research_result.results:
            citations.append(Citation(
                title=item.title,
                source_name=item.source_name,
                source_domain=item.source_type,
                url=item.url,
                snippet=item.snippet,
                confidence="medium" if item.source_type == "official" else "low",
            ))
        return citations

    def _determine_guidance_status(
        self,
        assessment: LocalKnowledgeAssessment,
        research_result: ResearchResult | None,
    ) -> str:
        """Tentukan status guidance."""
        if assessment.knowledge_status == KNOWN:
            return "known"
        elif assessment.knowledge_status == PARTIAL:
            if research_result and research_result.is_success():
                return "partial_with_research"
            return "partial"
        else:  # UNKNOWN
            if research_result and research_result.is_success():
                return "unknown_with_research"
            return "unknown"

    def _build_explanation(
        self,
        assessment: LocalKnowledgeAssessment,
        research_result: ResearchResult | None,
    ) -> str:
        """Bangun penjelasan untuk guidance."""
        parts = [assessment.explanation]

        if assessment.knowledge_status == PARTIAL:
            parts.append("Masalah memiliki kecocokan sebagian dengan Knowledge Base lokal.")
        elif assessment.knowledge_status == UNKNOWN:
            parts.append("Masalah tidak dikenali oleh Knowledge Base lokal.")

        if assessment.clarification_needed:
            parts.append("Diperlukan klarifikasi tambahan untuk diagnosis yang akurat.")

        return " ".join(parts)


def create_guidance_engine(
    symptoms: dict[str, dict[str, Any]],
    categories: dict[str, dict[str, Any]],
    tests: dict[str, dict[str, Any]],
    external_provider: ResearchProvider | None = None,
) -> GuidanceEngine:
    """Factory function untuk membuat GuidanceEngine."""
    return GuidanceEngine(symptoms, categories, tests, external_provider)


def get_default_external_provider() -> OfficialDocsProvider:
    """Dapatkan default external provider (OfficialDocsProvider).
    
    Default disabled untuk keamanan. Aktifkan secara eksplisit jika diperlukan.
    """
    return create_official_docs_provider(enabled=False)