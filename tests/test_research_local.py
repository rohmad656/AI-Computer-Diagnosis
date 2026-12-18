"""Test local knowledge assessment tanpa menyentuh state diagnosis/UCS."""

from __future__ import annotations

import copy

from core.knowledge_base import load_diagnostic_tests, load_symptoms
from core.research_local import assess_local_knowledge
from core.research_models import KNOWN, PARTIAL, UNKNOWN


def _data():
    symptoms_data = load_symptoms()
    tests_data = load_diagnostic_tests()
    symptoms = {s["id"]: s for s in symptoms_data["symptoms"]}
    categories = {c["id"]: c for c in symptoms_data["categories"]}
    tests = {t["id"]: t for t in tests_data["tests"]}
    return symptoms, categories, tests


def test_known_complete_coverage():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge("komputer panas", "", symptoms, categories, tests)
    assert result.knowledge_status == KNOWN
    assert result.related_categories == ["overheating"]
    assert "test_cpu_gpu_temp" in result.available_tests
    assert result.available_recommendations
    assert result.clarification_needed is False


def test_partial_match_is_not_known():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge("layar biru", "", symptoms, categories, tests)
    assert result.knowledge_status == PARTIAL
    assert result.match_status == "partial_match"
    assert result.clarification_needed is True
    assert "ambiguous_match" in result.missing_coverage


def test_known_without_tests_becomes_partial():
    symptoms, categories, tests = _data()
    tests = copy.deepcopy(tests)
    for tid in [tid for tid, t in tests.items() if t["category"] == "overheating"]:
        del tests[tid]
    result = assess_local_knowledge("komputer panas", "", symptoms, categories, tests)
    assert result.knowledge_status == PARTIAL
    assert "missing_tests" in result.missing_coverage


def test_known_without_recommendations_becomes_partial():
    symptoms, categories, tests = _data()
    categories = copy.deepcopy(categories)
    categories["overheating"]["recommendations"] = []
    result = assess_local_knowledge("komputer panas", "", symptoms, categories, tests)
    assert result.knowledge_status == PARTIAL
    assert "missing_recommendations" in result.missing_coverage


def test_unknown_without_candidates():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge("mesin kopi tidak menyala", "", symptoms, categories, tests)
    assert result.knowledge_status == UNKNOWN
    assert "no_local_symptom" in result.missing_coverage
    assert result.clarification_needed is False


def test_unknown_without_valid_categories():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge("layar biru", "", symptoms, {}, tests)
    assert result.knowledge_status == UNKNOWN
    assert "no_related_categories" in result.missing_coverage


def test_custom_symptom_without_builtin_mapping_is_partial():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge("display rusak", "", symptoms, categories, tests)
    assert result.knowledge_status == PARTIAL
    assert "custom_symptom_only" in result.missing_coverage


def test_valid_bsod_is_known_when_coverage_complete():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge("", "MEMORY_MANAGEMENT", symptoms, categories, tests)
    assert result.knowledge_status == KNOWN
    assert result.related_categories


def test_no_code_with_text_is_known():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge(
        "laptop panas", "tidak ada kode error", symptoms, categories, tests
    )
    assert result.knowledge_status == KNOWN


def test_negated_symptom_not_positive_candidate():
    symptoms, categories, tests = _data()
    result = assess_local_knowledge("Laptop tidak panas.", "", symptoms, categories, tests)
    assert result.knowledge_status == UNKNOWN
    assert result.matched_symptom_ids == []
    assert "panas" in result.negated_aliases
