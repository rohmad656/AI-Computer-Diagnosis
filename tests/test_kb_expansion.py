"""Pengujian perluasan knowledge base (Fase 1): 25 gejala, 12 tes, 4 kategori."""

from __future__ import annotations

from pathlib import Path

from core.knowledge_base import load_diagnostic_tests, load_symptoms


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
