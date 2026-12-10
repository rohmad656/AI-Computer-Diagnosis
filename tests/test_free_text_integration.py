"""Integration tests for free-text description processing and diagnosis integration."""

from core.symptom_matcher import (
    match_free_text,
    suggest_symptoms_from_text,
    create_user_defined_symptom,
)
from app import merge_symptom_ids
from core.diagnosis import initialize_diagnosis, apply_test_result, evaluate_diagnosis
from core.knowledge_base import load_symptoms


def _all_symptoms():
    return {s["id"]: s for s in load_symptoms()["symptoms"]}


def test_single_match_status():
    """Deskripsi cocok dengan satu gejala -> match."""
    syms = _all_symptoms()
    res = suggest_symptoms_from_text("komputer panas", "", syms)
    assert res["match_status"] == "match"
    assert res["suggested_symptom_ids"] == ["sym_fan_loud_hot"]
    assert res["requires_confirmation"] is True


def test_multiple_match_partial_status():
    """Deskripsi cocok dengan beberapa gejala -> partial_match."""
    syms = _all_symptoms()
    res = suggest_symptoms_from_text("layar biru", "", syms)
    assert res["match_status"] == "partial_match"
    assert len(res["suggested_symptom_ids"]) > 1


def test_no_match_status():
    """Deskripsi tidak cocok -> no_match."""
    syms = _all_symptoms()
    res = suggest_symptoms_from_text("mesin kopi tidak menyala", "", syms)
    assert res["match_status"] == "no_match"
    assert res["suggested_symptom_ids"] == []


def test_negation_suppresses_candidates():
    """Kata negasi dalam klausa mencegah pencocokan alias."""
    ids = list(_all_symptoms().keys())
    res = match_free_text("Laptop tidak panas.", ids)
    assert res["matched_symptoms"] == []
    assert "panas" in res["negated_aliases"]


def test_negation_across_clauses():
    """Negasi hanya berlaku di klausa yang sama."""
    ids = list(_all_symptoms().keys())
    res = match_free_text("tidak panas tetapi RAM bermasalah", ids)
    assert "panas" in res["negated_aliases"]
    assert "sym_app_crash_random" in res["matched_symptoms"] or "sym_bsod_memory_management" in res["matched_symptoms"]


def test_negation_prevents_custom_symptom():
    """Keyword inference di create_user_defined_symptom mengabaikan klausa bernada negasi."""
    # "RAM tidak bermasalah" -> klausa mengandung "tidak", keyword "ram" harus dilewati
    res = create_user_defined_symptom("RAM tidak bermasalah.", "")
    assert res["success"] is False


def test_no_code_custom_symptom():
    """Pernyataan no_code tidak disimpan sebagai error_code."""
    res = create_user_defined_symptom("laptop panas", "tidak ada kode error")
    assert res["success"] is True
    assert res["symptom"]["error_code"] == ""
    assert "overheating" in res["symptom"]["related_categories"]


def test_empty_input_no_code():
    """Input kosong + no_code -> gagal (input kosong)."""
    res = create_user_defined_symptom("", "tidak ada kode error")
    assert res["success"] is False
    assert "kosong" in res["message"]


def test_merge_symptom_ids_no_duplicates():
    existing = ["sym_fan_loud_hot"]
    additions = ["sym_fan_loud_hot", "sym_bsod_driver"]
    merged = merge_symptom_ids(existing, additions)
    assert merged == ["sym_fan_loud_hot", "sym_bsod_driver"]
    # Tidak ada duplikat
    assert len(merged) == len(set(merged))


def test_merge_with_empty():
    assert merge_symptom_ids([], ["a", "b"]) == ["a", "b"]
    assert merge_symptom_ids(["x"], []) == ["x"]


def test_diagnosis_only_confirmed_symptoms():
    """initialize_diagnosis hanya menerima gejala yang dikonfirmasi (merged)."""
    state = initialize_diagnosis(
        ["sym_fan_loud_hot"], custom_symptoms={}
    )
    assert state.initial_symptoms == frozenset({"sym_fan_loud_hot"})
    assert state.possible_categories == frozenset({"overheating"})
    # Gejala yang ditolak tidak ada dalam state
    assert "sym_disk_slow_freeze" not in state.initial_symptoms


def test_original_text_preserved():
    syms = _all_symptoms()
    res = suggest_symptoms_from_text("laptop panas dan lemot", "", syms)
    assert res["original_text"] == "laptop panas dan lemot"


def test_bsod_code_preserved():
    syms = _all_symptoms()
    res = suggest_symptoms_from_text("bluescreen", "MEMORY_MANAGEMENT", syms)
    assert res["bsod_code"] == "MEMORY_MANAGEMENT"
    assert "sym_bsod_memory_management" in res["suggested_symptom_ids"]


def test_negated_aliases_in_suggestion():
    syms = _all_symptoms()
    res = suggest_symptoms_from_text("Laptop tidak panas.", "", syms)
    assert res["match_status"] == "no_match"
    assert "panas" in res["negated_aliases"]
    assert res["suggested_symptom_ids"] == []
