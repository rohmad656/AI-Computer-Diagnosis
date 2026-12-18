"""Pengujian perluasan knowledge base (Fase 1): 25 gejala, 12 tes, 4 kategori."""

from __future__ import annotations

from pathlib import Path

from core.knowledge_base import load_diagnostic_tests, load_symptoms
from core.symptom_matcher import BSOD_MAP, match_free_text
from evaluation.run_evaluation import run_ucs_for_case


def test_symptom_count_is_25() -> None:
    """Knowledge base harus punya 25 gejala setelah perluasan Fase 1."""
    assert len(load_symptoms()["symptoms"]) == 25


def test_new_symptom_ids_present() -> None:
    """12 gejala baru harus terdaftar di KB."""
    ids = {s["id"] for s in load_symptoms()["symptoms"]}
    assert {
        "sym_thermal_throttle",
        "sym_gpu_artifact",
        "sym_driver_update_failed",
        "sym_device_disabled",
        "sym_bsod_system_service",
        "sym_os_update_failed",
        "sym_disk_clicking_sound",
        "sym_smart_warning",
        "sym_file_corrupt",
        "sym_ram_detected_less",
        "sym_bsod_page_fault",
        "sym_memtest_error",
    } <= ids


def test_new_symptoms_matchable_from_free_text() -> None:
    """Gejala baru harus dicocokkan dari deskripsi bebas."""
    all_ids = [s["id"] for s in load_symptoms()["symptoms"]]
    cases = {
        "thermal throttling": "sym_thermal_throttle",
        "gpu artifact": "sym_gpu_artifact",
        "update driver gagal": "sym_driver_update_failed",
        "device disabled": "sym_device_disabled",
        "system service exception": "sym_bsod_system_service",
        "update windows gagal": "sym_os_update_failed",
        "harddisk berbunyi klik": "sym_disk_clicking_sound",
        "smart warning": "sym_smart_warning",
        "file rusak": "sym_file_corrupt",
        "ram terdeteksi lebih kecil": "sym_ram_detected_less",
        "page fault": "sym_bsod_page_fault",
        "memtest error": "sym_memtest_error",
    }
    for text, expected in cases.items():
        result = match_free_text(text, all_ids)
        assert expected in result["matched_symptoms"], f"{text} -> {result}"


def test_bsod_mapping_includes_new_symptoms() -> None:
    """BSOD map harus merujuk ke gejala baru untuk kode yang relevan."""
    assert "sym_bsod_system_service" in BSOD_MAP["SYSTEM_SERVICE_EXCEPTION"]["candidate_symptoms"]
    assert "sym_bsod_page_fault" in BSOD_MAP["PAGE_FAULT_IN_NONPAGED_AREA"]["candidate_symptoms"]


NEW_TESTS = (
    "test_gpu_temperature",
    "test_thermal_throttling",
    "test_driver_version_check",
    "test_disk_surface_scan",
    "test_ram_slot_isolation",
)

DATASETS = (
    ("data/extended_dataset.json", "cases", "simulated_test_results"),
    ("evaluation/evaluation_dataset.json", "test_cases", "simulated_results"),
    ("evaluation/skenario_tak_lazim.json", "scenarios", "simulated_results"),
    ("data/test_cases.json", "test_cases", "simulated_test_results"),
)


def _cases(path: str, key: str):
    import json

    return json.loads(Path(path).read_text(encoding="utf-8"))[key]


def test_test_count_is_12() -> None:
    """Knowledge base harus punya 12 tes setelah perluasan Fase 1."""
    from core.knowledge_base import validate_knowledge_base

    assert len(load_diagnostic_tests()["tests"]) == 12
    r = validate_knowledge_base()
    assert (r["valid"], r["categories_count"], r["symptoms_count"], r["tests_count"]) == (True, 4, 25, 12)


def test_new_test_ids_present() -> None:
    """5 tes baru harus terdaftar di KB."""
    ids = {t["id"] for t in load_diagnostic_tests()["tests"]}
    assert set(NEW_TESTS) <= ids


def test_every_case_has_new_test_outcomes() -> None:
    """Setiap kasus di semua dataset harus sudah memiliki outcome untuk 5 tes baru."""
    for path, key, results_key in DATASETS:
        for case in _cases(path, key):
            results = case[results_key]
            for tid in NEW_TESTS:
                assert tid in results, f"{path}:{case.get('id')} missing {tid}"
                assert results[tid] == "inconclusive"


def test_no_case_raises_value_error_in_ucs() -> None:
    """UCS tidak boleh melempar ValueError untuk semua kasus di semua dataset."""
    for path, key, results_key in DATASETS:
        for case in _cases(path, key):
            payload = {
                "case_id": case.get("id", case.get("case_id")),
                "initial_symptoms": case["initial_symptoms"],
                "simulated_results": case[results_key],
            }
            result = run_ucs_for_case(payload)
            assert result["status"] != "ERROR", f"{payload['case_id']}: UCS ERROR"
