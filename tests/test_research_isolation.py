"""Test isolasi local assessment/guidance dari state diagnosis dan UCS."""

from __future__ import annotations

import copy

from app import (
    DIAGNOSIS_STATE_DEFAULTS,
    ENABLE_RESEARCH_GUIDANCE,
    clear_diagnosis_state,
)
from core.diagnosis import initialize_diagnosis
from core.knowledge_base import load_diagnostic_tests, load_symptoms
from core.research_guidance import build_offline_guidance
from core.research_local import assess_local_knowledge


def _data():
    symptoms_data = load_symptoms()
    tests_data = load_diagnostic_tests()
    symptoms = {s["id"]: s for s in symptoms_data["symptoms"]}
    categories = {c["id"]: c for c in symptoms_data["categories"]}
    tests = {t["id"]: t for t in tests_data["tests"]}
    return symptoms, categories, tests


def test_assessment_does_not_mutate_diagnosis_state(monkeypatch):
    symptoms, categories, tests = _data()
    state = initialize_diagnosis(["sym_fan_loud_hot"])
    before = state

    # Jika assessment memanggil initialize_diagnosis, test ini akan gagal.
    def _forbidden(*args, **kwargs):
        raise AssertionError("assess_local_knowledge tidak boleh memanggil initialize_diagnosis")

    monkeypatch.setattr("core.diagnosis.initialize_diagnosis", _forbidden)

    assessment = assess_local_knowledge("komputer panas", "", symptoms, categories, tests)
    guidance = build_offline_guidance(assessment)

    assert state == before
    assert guidance.ucs_eligible is False
    assert guidance.is_diagnosis is False


def test_assessment_does_not_mutate_knowledge_base_inputs():
    symptoms, categories, tests = _data()
    symptoms_before = copy.deepcopy(symptoms)
    categories_before = copy.deepcopy(categories)
    tests_before = copy.deepcopy(tests)

    assess_local_knowledge("komputer panas", "", symptoms, categories, tests)

    assert symptoms == symptoms_before
    assert categories == categories_before
    assert tests == tests_before


def test_research_default_flag_is_off():
    assert ENABLE_RESEARCH_GUIDANCE is False


def test_reset_clears_research_state():
    session = dict(DIAGNOSIS_STATE_DEFAULTS)
    session["research_assessment"] = {"knowledge_status": "unknown"}
    session["research_guidance"] = {"summary": "fallback"}
    session["research_status"] = "unknown"
    session["manual_user_data"] = "keep-me"

    clear_diagnosis_state(session)

    assert session["research_assessment"] is None
    assert session["research_guidance"] is None
    assert session["research_status"] is None
    assert session["manual_user_data"] == "keep-me"


def test_guidance_does_not_expose_ucs_fields():
    symptoms, categories, tests = _data()
    assessment = assess_local_knowledge("layar hitam", "", symptoms, categories, tests)
    guidance = build_offline_guidance(assessment).as_dict()

    assert guidance["is_diagnosis"] is False
    assert guidance["ucs_eligible"] is False
    assert guidance["sources"] == []
    assert "supporting_evidence" not in guidance
    assert "contradicting_evidence" not in guidance
