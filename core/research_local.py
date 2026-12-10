"""Penilaian lokal: apakah masalah pengguna tercakup Knowledge Base lokal."""

from __future__ import annotations

from typing import Any

from core.research_models import KNOWN, PARTIAL, UNKNOWN, LocalKnowledgeAssessment
from core.symptom_matcher import create_user_defined_symptom, suggest_symptoms_from_text


def _unique(items: list[str]) -> list[str]:
    """Pertahankan urutan sambil menghapus duplikasi."""
    result: list[str] = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


def assess_local_knowledge(
    text: str,
    bsod_code: str,
    symptoms: dict[str, dict[str, Any]],
    categories: dict[str, dict[str, Any]],
    tests: dict[str, dict[str, Any]],
) -> LocalKnowledgeAssessment:
    """Nilai cakupan Knowledge Base lokal untuk deskripsi pengguna.

    Fungsi ini hanya membaca input. Fungsi tidak memanggil UCS, tidak mengubah
    state diagnosis, dan tidak memasukkan kandidat ke ``symptom_selector``.
    """
    original_text = text or ""
    code = bsod_code or ""
    analysis = suggest_symptoms_from_text(original_text, code, symptoms)
    text_result = analysis.get("text_result") or {}
    bsod_result = analysis.get("bsod_result") or {}

    suggested = list(analysis.get("suggested_symptom_ids") or [])
    matched = list(text_result.get("matched_symptoms") or [])
    negated_aliases = list(text_result.get("negated_aliases") or [])
    match_status = analysis.get("match_status", "no_match")

    related_categories: list[str] = []
    for symptom_id in suggested:
        symptom = symptoms.get(symptom_id)
        if not symptom:
            continue
        for category_id in symptom.get("related_categories") or []:
            if category_id in categories and category_id not in related_categories:
                related_categories.append(category_id)

    # Custom symptom dapat memberi konteks kategori, tetapi tidak dianggap
    # sebagai gejala built-in yang sudah dikenal.
    custom_result = create_user_defined_symptom(original_text, code)
    custom_categories: list[str] = []
    if custom_result.get("success"):
        custom_symptom = custom_result.get("symptom") or {}
        for category_id in custom_symptom.get("related_categories") or []:
            if category_id in categories and category_id not in custom_categories:
                custom_categories.append(category_id)
                if category_id not in related_categories:
                    related_categories.append(category_id)

    tests_for_categories = [
        test_id
        for test_id, test in tests.items()
        if test.get("category") in related_categories
    ]

    recommendations: list[str] = []
    for category_id in related_categories:
        for recommendation in categories[category_id].get("recommendations") or []:
            if recommendation not in recommendations:
                recommendations.append(recommendation)

    missing_coverage: list[str] = []
    if not suggested and not custom_categories:
        knowledge_status = UNKNOWN
        missing_coverage.append("no_local_symptom")
        explanation = (
            "Tidak ada gejala atau kategori lokal yang dapat dipetakan dari deskripsi ini. "
            "Masalah belum dikenal oleh Knowledge Base lokal."
        )
    elif not related_categories:
        knowledge_status = UNKNOWN
        missing_coverage.append("no_related_categories")
        explanation = (
            "Kandidat gejala ditemukan, tetapi tidak ada kategori lokal yang valid. "
            "Masalah belum dapat dipetakan ke Knowledge Base."
        )
    else:
        categories_without_tests = [
            category_id
            for category_id in related_categories
            if not any(
                test.get("category") == category_id
                for test in tests.values()
            )
        ]
        categories_without_recommendations = [
            category_id
            for category_id in related_categories
            if not categories[category_id].get("recommendations")
        ]

        if categories_without_tests:
            missing_coverage.append("missing_tests")
        if categories_without_recommendations:
            missing_coverage.append("missing_recommendations")
        if custom_categories and not suggested:
            missing_coverage.append("custom_symptom_only")
        if match_status == "partial_match":
            missing_coverage.append("ambiguous_match")
        if not suggested and custom_categories:
            missing_coverage.append("no_builtin_symptom")

        bsod_recognized = bool(bsod_result.get("found"))
        has_clear_local_match = bsod_recognized or match_status == "match"
        complete_coverage = not categories_without_tests and not categories_without_recommendations

        if has_clear_local_match and complete_coverage and not (custom_categories and not suggested):
            knowledge_status = KNOWN
            explanation = (
                "Masalah memiliki gejala/kode BSOD yang dikenali, kategori lokal yang valid, "
                "serta pemeriksaan dan rekomendasi yang tersedia."
            )
        else:
            knowledge_status = PARTIAL
            if not missing_coverage:
                missing_coverage.append("requires_clarification")
            explanation = (
                "Masalah hanya memiliki kecocokan sebagian atau cakupan lokal belum lengkap. "
                "Diperlukan klarifikasi atau pemeriksaan tambahan sebelum diagnosis."
            )

    return LocalKnowledgeAssessment(
        knowledge_status=knowledge_status,
        original_text=original_text,
        matched_symptom_ids=_unique(matched),
        suggested_symptom_ids=_unique(suggested),
        related_categories=_unique(related_categories),
        available_tests=_unique(tests_for_categories),
        available_recommendations=_unique(recommendations),
        missing_coverage=_unique(missing_coverage),
        clarification_needed=knowledge_status == PARTIAL,
        explanation=explanation,
        match_status=match_status,
        negated_aliases=_unique(negated_aliases),
    )
