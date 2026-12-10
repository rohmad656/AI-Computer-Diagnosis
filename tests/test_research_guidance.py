"""Test panduan fallback lokal yang aman dan terpisah dari UCS."""

from __future__ import annotations

from core.research_guidance import build_offline_guidance
from core.research_models import UNKNOWN, LocalKnowledgeAssessment


def _assessment(text: str, categories: list[str] | None = None) -> LocalKnowledgeAssessment:
    return LocalKnowledgeAssessment(
        knowledge_status=UNKNOWN,
        original_text=text,
        related_categories=categories or [],
    )


def _assert_safe_guidance(guidance):
    assert guidance.summary
    assert guidance.checks
    assert guidance.solutions
    assert guidance.safety_warnings
    assert guidance.clarifying_questions
    assert guidance.confidence == "low"
    assert guidance.is_diagnosis is False
    assert guidance.ucs_eligible is False
    assert guidance.sources == []
    assert guidance.source_status == "local_fallback"
    assert "bukan riset eksternal" in guidance.status_note.lower()


def test_power_guidance():
    guidance = build_offline_guidance(_assessment("tombol power laptop tidak bisa"))
    assert guidance.topic == "power"
    _assert_safe_guidance(guidance)


def test_display_guidance():
    guidance = build_offline_guidance(_assessment("laptop menyala tetapi layar hitam"))
    assert guidance.topic == "display"
    _assert_safe_guidance(guidance)


def test_overheating_guidance():
    guidance = build_offline_guidance(_assessment("laptop panas dan kipas kencang"))
    assert guidance.topic == "thermal"
    _assert_safe_guidance(guidance)


def test_storage_guidance():
    guidance = build_offline_guidance(_assessment("hardisk lambat dan sering freeze"))
    assert guidance.topic == "storage"
    _assert_safe_guidance(guidance)


def test_unknown_guidance():
    guidance = build_offline_guidance(_assessment("perangkat aneh bermasalah"))
    assert guidance.topic == "unknown"
    _assert_safe_guidance(guidance)


def test_guidance_has_no_diagnosis_claim():
    guidance = build_offline_guidance(_assessment("layar hitam"))
    text = " ".join(
        [guidance.summary]
        + guidance.checks
        + guidance.solutions
        + guidance.limitations
    ).lower()
    assert "pasti" not in text or "belum" in text or "tidak" in text
    assert guidance.is_diagnosis is False
    assert guidance.ucs_eligible is False
