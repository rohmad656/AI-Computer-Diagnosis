"""Characterization dan regression test untuk validasi kode BSOD."""

import pytest

from core.symptom_matcher import BSOD_MAP, validate_bsod_code


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_bsod_returns_empty_status(value):
    assert validate_bsod_code(value) == {"status": "empty"}


@pytest.mark.parametrize(
    "value",
    [
        "tidak ada",
        "tidak ada kode error",
        "tidak ada kode error.",
        "tidak ada kode error!",
        "TIDAK ADA KODE ERROR",
        "none",
        "n/a",
        "N/A",
        "-",
    ],
)
def test_no_code_phrases_return_no_code_status(value):
    assert validate_bsod_code(value)["status"] == "no_code"


def test_valid_bsod_name_is_still_recognized():
    result = validate_bsod_code("MEMORY_MANAGEMENT")
    assert result["status"] == "valid"
    assert result["canonical"] == BSOD_MAP["MEMORY_MANAGEMENT"]


@pytest.mark.parametrize("value", ["00000024", "0x00000024", "0X00000024"])
def test_valid_hex_variants_are_normalized(value):
    result = validate_bsod_code(value)
    assert result["status"] == "valid"
    assert result["canonical"] == BSOD_MAP["NTFS_FILE_SYSTEM"]


def test_hex_only_unknown_code_is_normalized_without_double_prefix():
    result = validate_bsod_code("0xDEADBEEF")
    assert result["status"] == "unknown_code"
    assert result["code"] == "0xdeadbeef"


def test_name_and_matching_hex_is_valid():
    result = validate_bsod_code("NTFS_FILE_SYSTEM (0x00000024)")
    assert result["status"] == "valid"
    assert result["canonical"] == BSOD_MAP["NTFS_FILE_SYSTEM"]


def test_name_and_hex_without_parentheses_is_valid():
    result = validate_bsod_code("NTFS_FILE_SYSTEM 0x00000024")
    assert result["status"] == "valid"
    assert result["canonical"] == BSOD_MAP["NTFS_FILE_SYSTEM"]


def test_conflicting_name_and_hex_returns_conflict():
    result = validate_bsod_code("FAT_FILE_SYSTEM (0x00000024)")
    assert result["status"] == "conflict"
    assert result["name"] == "FAT_FILE_SYSTEM"
    assert result["hex"] == "0x00000024"
    assert result["expected_name"] == "NTFS_FILE_SYSTEM"


def test_unknown_bsod_name_is_reported_as_unknown():
    result = validate_bsod_code("BOGUS_CODE")
    assert result["status"] == "unknown"
    assert result["name"] == "BOGUS_CODE"


def test_long_free_text_is_not_treated_as_bsod_code():
    result = validate_bsod_code(
        "laptop saya sering mati sendiri saat bermain game dan layar menjadi hitam"
    )
    assert result["status"] == "invalid_format"


def test_existing_valid_name_with_hex_behavior_is_preserved():
    result = validate_bsod_code("FAT_FILE_SYSTEM (0x00000023)")
    assert result["status"] == "valid"
    assert result["canonical"] == BSOD_MAP["FAT_FILE_SYSTEM"]


def test_existing_valid_name_without_hex_behavior_is_preserved():
    result = validate_bsod_code("DPC_WATCHDOG_VIOLATION")
    assert result["status"] == "valid"
    assert result["canonical"] == BSOD_MAP["DPC_WATCHDOG_VIOLATION"]
