"""Model data untuk local knowledge assessment dan offline guidance."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


KNOWN = "known"
PARTIAL = "partial"
UNKNOWN = "unknown"


@dataclass
class LocalKnowledgeAssessment:
    """Hasil pemeriksaan cakupan Knowledge Base lokal."""

    knowledge_status: str
    original_text: str
    matched_symptom_ids: list[str] = field(default_factory=list)
    suggested_symptom_ids: list[str] = field(default_factory=list)
    related_categories: list[str] = field(default_factory=list)
    available_tests: list[str] = field(default_factory=list)
    available_recommendations: list[str] = field(default_factory=list)
    missing_coverage: list[str] = field(default_factory=list)
    clarification_needed: bool = False
    explanation: str = ""
    match_status: str = "no_match"
    negated_aliases: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        """Kembalikan representasi dictionary untuk session state/UI."""
        return asdict(self)


@dataclass
class OfflineGuidance:
    """Panduan fallback lokal yang tidak digunakan sebagai diagnosis UCS."""

    summary: str
    checks: list[str] = field(default_factory=list)
    solutions: list[str] = field(default_factory=list)
    safety_warnings: list[str] = field(default_factory=list)
    clarifying_questions: list[str] = field(default_factory=list)
    confidence: str = "low"
    limitations: list[str] = field(default_factory=list)
    is_diagnosis: bool = False
    ucs_eligible: bool = False
    sources: list[dict[str, Any]] = field(default_factory=list)
    source_status: str = "local_fallback"
    status_note: str = (
        "Panduan ini berasal dari fallback lokal, bukan riset eksternal. "
        "Panduan bukan diagnosis dan tidak digunakan oleh UCS."
    )
    knowledge_status: str = UNKNOWN
    topic: str = "unknown"
    possible_causes: list[str] = field(default_factory=list)
    cost_estimate: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Kembalikan representasi dictionary untuk session state/UI."""
        return asdict(self)
