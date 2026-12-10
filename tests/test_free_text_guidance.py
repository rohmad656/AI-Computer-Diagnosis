"""Test penyempurnaan analisis Deskripsi Masalah dan panduan solusi (Tahap 3.6.2)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from core.knowledge_base import load_diagnostic_tests, load_symptoms
from core.knowledge_proposals import KnowledgeProposalQueue
from core.research_engine import create_guidance_engine
from core.research_guidance import build_offline_guidance
from core.research_models import UNKNOWN, LocalKnowledgeAssessment


def _data():
    symptoms_data = load_symptoms()
    tests_data = load_diagnostic_tests()
    symptoms = {s["id"]: s for s in symptoms_data["symptoms"]}
    categories = {c["id"]: c for c in symptoms_data["categories"]}
    tests = {t["id"]: t for t in tests_data["tests"]}
    return symptoms, categories, tests


def _engine():
    symptoms, categories, tests = _data()
    return create_guidance_engine(
        symptoms=symptoms,
        categories=categories,
        tests=tests,
        external_provider=None,
    )


def _assessment(text: str) -> LocalKnowledgeAssessment:
    return LocalKnowledgeAssessment(knowledge_status=UNKNOWN, original_text=text)


LIQUID_TEXT = "Laptop saya terkena air, sekarang tombol power tidak bisa digunakan."


class TestNewProblemGuidance:
    def test_description_produces_guidance(self):
        result = _engine().build_guidance(LIQUID_TEXT, "", enable_external_research=False)
        assert result.knowledge_status == "unknown"
        assert result.offline_guidance is not None
        guidance = result.offline_guidance
        assert guidance.summary
        assert guidance.checks
        assert guidance.solutions
        assert guidance.safety_warnings

    def test_liquid_and_power_button_handled_safely(self):
        result = _engine().build_guidance(LIQUID_TEXT, "", enable_external_research=False)
        guidance = result.offline_guidance
        assert guidance.topic == "liquid"

        checks = " ".join(guidance.checks).lower()
        assert "matikan" in checks
        assert "lepaskan charger" in checks or "lepas charger" in checks
        assert "menyalakan" in checks and "mengisi daya" in checks
        assert "panas langsung" in checks

        solutions = " ".join(guidance.solutions).lower()
        assert "teknisi" in solutions
        assert "keyboard" in solutions

        warnings = " ".join(guidance.safety_warnings).lower()
        assert "menekan tombol power" in warnings

    def test_no_definitive_damage_claim(self):
        result = _engine().build_guidance(LIQUID_TEXT, "", enable_external_research=False)
        guidance = result.offline_guidance

        assert guidance.is_diagnosis is False
        assert guidance.ucs_eligible is False
        assert guidance.confidence == "low"

        combined = " ".join(
            [guidance.summary] + guidance.possible_causes + guidance.checks
        ).lower()
        # Tidak boleh mengklaim komponen "pasti rusak".
        assert "pasti rusak" not in combined
        assert "dipastikan rusak" not in combined
        # Semua kemungkinan penyebab memakai bahasa ketidakpastian.
        for cause in guidance.possible_causes:
            assert "kemungkinan" in cause.lower()

    def test_cost_not_fabricated(self):
        result = _engine().build_guidance(LIQUID_TEXT, "", enable_external_research=False)
        cost = result.offline_guidance.cost_estimate

        assert cost["status"] == "not_estimated"
        assert cost["label"] == "Belum dapat diestimasikan"
        assert cost["inspection_required"] is True
        assert cost["depends_on"]

        for value in cost.get("breakdown", {}).values():
            assert value == "Belum dapat diestimasikan"

        text = " ".join([cost["reason"], cost["note"], cost["label"]])
        assert "Rp" not in text
        assert "juta" not in text.lower()

    def test_old_result_structure_preserved(self):
        guidance = build_offline_guidance(_assessment(LIQUID_TEXT))
        assert guidance.summary
        assert guidance.checks
        assert guidance.solutions
        assert guidance.safety_warnings
        assert guidance.clarifying_questions
        assert guidance.limitations
        assert guidance.confidence == "low"
        assert guidance.source_status == "local_fallback"
        assert guidance.sources == []
        assert "bukan riset eksternal" in guidance.status_note.lower()


class TestKnownProblemUnchanged:
    def test_known_problem_has_no_offline_guidance(self):
        result = _engine().build_guidance("komputer panas", "", enable_external_research=False)
        assert result.knowledge_status == "known"
        assert result.offline_guidance is None

    def test_known_problem_still_matches_symptom(self):
        from core.symptom_matcher import suggest_symptoms_from_text

        symptoms, _, _ = _data()
        res = suggest_symptoms_from_text("komputer panas", "", symptoms)
        assert res["match_status"] == "match"
        assert res["suggested_symptom_ids"] == ["sym_fan_loud_hot"]


class TestProposalStillExplicit:
    def test_proposal_default_pending_and_not_in_kb(self):
        from core.diagnosis import initialize_diagnosis
        from core.knowledge_proposals import create_proposal_from_guidance

        result = _engine().build_guidance(LIQUID_TEXT, "", enable_external_research=False)
        proposal = create_proposal_from_guidance(result)
        assert proposal.status == "pending"

        # KB tidak berubah oleh proposal.
        before = {s["id"] for s in load_symptoms()["symptoms"]}
        tmpdir = Path(tempfile.mkdtemp(prefix="proposal_"))
        queue = KnowledgeProposalQueue(storage_path=tmpdir / "p.json")
        queue.add(proposal)
        queue.update_status(proposal.proposal_id, "approved")
        after = {s["id"] for s in load_symptoms()["symptoms"]}
        assert before == after

        # UCS tetap berjalan normal pada gejala yang dikenal.
        state = initialize_diagnosis(["sym_fan_loud_hot"])
        assert state.possible_categories == frozenset({"overheating"})


class TestFreeTextPanelUI:
    def _run_panel(self, monkeypatch, tmp_path):
        import core.knowledge_proposals as kp
        from streamlit.testing.v1 import AppTest

        queue = KnowledgeProposalQueue(storage_path=tmp_path / "ui.json")
        monkeypatch.setattr(kp, "_default_queue", queue, raising=False)

        script = (
            "import streamlit as st\n"
            "import app\n"
            "from core.knowledge_base import load_symptoms, load_diagnostic_tests\n"
            "sd=load_symptoms(); td=load_diagnostic_tests()\n"
            'symptoms={s["id"]:s for s in sd["symptoms"]}\n'
            'categories={c["id"]:c for c in sd["categories"]}\n'
            'tests={t["id"]:t for t in td["tests"]}\n'
            "app.render_free_text_panel(symptoms, categories, tests)\n"
        )
        at = AppTest.from_string(script, default_timeout=180).run()
        return at, queue

    def test_analyze_button_renders_guidance_and_cost(self, monkeypatch, tmp_path):
        at, queue = self._run_panel(monkeypatch, tmp_path)
        at.text_area(key="free_text_input").set_value(LIQUID_TEXT)
        at.button(key="btn_analyze_text").click().run()

        assert not at.exception
        md = "\n".join((m.value or "") for m in at.markdown)
        assert "Kemungkinan penyebab" in md
        assert "Estimasi biaya perbaikan" in md
        assert any("Belum dapat diestimasikan" in (i.value or "") for i in at.info)
        # Tidak ada proposal yang dibuat otomatis saat analisis.
        assert queue.get_stats()["total"] == 0

    def test_save_from_analysis_requires_explicit_click(self, monkeypatch, tmp_path):
        at, queue = self._run_panel(monkeypatch, tmp_path)
        at.text_area(key="free_text_input").set_value(LIQUID_TEXT)
        at.button(key="btn_analyze_text").click().run()

        assert any(b.label == "Simpan sebagai Proposal Pengetahuan" for b in at.button)
        assert queue.get_stats()["total"] == 0

        at.button(key="btn_save_proposal").click().run()
        assert queue.get_stats()["total"] == 1

    def test_known_problem_shows_candidate_selection(self, monkeypatch, tmp_path):
        at, queue = self._run_panel(monkeypatch, tmp_path)
        at.text_area(key="free_text_input").set_value("komputer panas")
        at.button(key="btn_analyze_text").click().run()

        assert not at.exception
        assert any(m.key == "free_text_candidate_selection" for m in at.multiselect)
        assert queue.get_stats()["total"] == 0


class TestNoRegressionFlags:
    def test_research_flag_still_off(self):
        from app import ENABLE_RESEARCH_GUIDANCE

        assert ENABLE_RESEARCH_GUIDANCE is False


# ---------------------------------------------------------------------------
# Tahap 3.6.3: relevansi topik & keselamatan paparan cairan
# ---------------------------------------------------------------------------
def _guidance_for(text: str):
    from core.research_guidance import build_offline_guidance
    from core.research_models import UNKNOWN, LocalKnowledgeAssessment

    return build_offline_guidance(
        LocalKnowledgeAssessment(knowledge_status=UNKNOWN, original_text=text)
    )


class TestTopicRelevance:
    def test_liquid_only(self):
        g = _guidance_for("Laptop terkena air tumpah kopi")
        assert g.topic == "liquid"

    def test_liquid_and_power_button(self):
        g = _guidance_for("Laptop terkena air dan tombol power tidak berfungsi")
        assert g.topic == "liquid"

    def test_liquid_and_wont_boot(self):
        g = _guidance_for("Laptop terkena air dan tidak mau menyala")
        assert g.topic == "liquid"

    def test_power_button_without_liquid(self):
        g = _guidance_for("Tombol power tidak berfungsi tanpa paparan cairan")
        assert g.topic == "power"

    def test_wont_boot_without_liquid(self):
        g = _guidance_for("Laptop tidak menyala")
        assert g.topic == "power"

    def test_negated_liquid_does_not_trigger_liquid(self):
        g = _guidance_for("Tombol power tidak berfungsi tapi laptop tidak terkena air")
        assert g.topic == "power"
        assert "paparan cairan" not in g.summary.lower()


class TestLiquidSafety:
    _FORBIDDEN_POWER_ACTIONS = (
        "coba adaptor/kabel daya lain",
        "biarkan perangkat terhubung ke adaptor",
        "coba nyalakan",
        "nyalakan dengan adaptor",
        "gunakan adaptor resmi",
    )

    def test_liquid_has_no_positive_power_actions(self):
        for text in (
            "Laptop saya terkena air, sekarang tombol power tidak bisa digunakan.",
            "Laptop terkena air dan tidak mau menyala",
            "laptop terkena minuman lalu mati total",
        ):
            g = _guidance_for(text)
            assert g.topic == "liquid"
            blob = " ".join(g.checks + g.solutions).lower()
            for phrase in self._FORBIDDEN_POWER_ACTIONS:
                assert phrase not in blob, (text, phrase)

    def test_liquid_contains_safe_directives(self):
        g = _guidance_for("Laptop saya terkena air, sekarang tombol power tidak bisa digunakan.")
        blob = " ".join(g.checks + g.solutions).lower()
        assert "matikan" in blob
        assert "lepaskan charger" in blob
        assert "jangan mencoba menyalakan" in blob
        assert "panas langsung" in blob
        assert "teknisi" in blob

        warnings = " ".join(g.safety_warnings).lower()
        assert "menekan tombol power" in warnings
        assert "melepas baterai internal sendiri" in warnings
        assert "menghubungkan kembali charger" in blob

    def test_liquid_states_damage_uncertain(self):
        g = _guidance_for("Laptop terkena air")
        assert "belum dapat dipastikan" in g.summary.lower()
        assert g.is_diagnosis is False
        assert g.ucs_eligible is False

    def test_power_template_still_used_for_plain_power(self):
        g = _guidance_for("Tombol power tidak berfungsi tanpa paparan cairan")
        assert g.topic == "power"
        blob = " ".join(g.checks + g.solutions).lower()
        # panduan power umum boleh menyarankan cek adaptor untuk kasus non-cairan
        assert "adaptor" in blob
        assert "paparan cairan" not in g.summary.lower()


class TestLiquidUIPriority:
    def _run_panel(self, monkeypatch, tmp_path):
        import core.knowledge_proposals as kp
        from streamlit.testing.v1 import AppTest

        queue = KnowledgeProposalQueue(storage_path=tmp_path / "ui.json")
        monkeypatch.setattr(kp, "_default_queue", queue, raising=False)
        script = (
            "import app\n"
            "from core.knowledge_base import load_symptoms, load_diagnostic_tests\n"
            "sd=load_symptoms(); td=load_diagnostic_tests()\n"
            'symptoms={s["id"]:s for s in sd["symptoms"]}\n'
            'categories={c["id"]:c for c in sd["categories"]}\n'
            'tests={t["id"]:t for t in td["tests"]}\n'
            "app.render_free_text_panel(symptoms, categories, tests)\n"
        )
        return AppTest.from_string(script, default_timeout=180).run()

    def test_render_shows_liquid_not_power(self, monkeypatch, tmp_path):
        at = self._run_panel(monkeypatch, tmp_path)
        at.text_area(key="free_text_input").set_value(
            "Laptop saya terkena air, sekarang tombol power tidak bisa digunakan."
        )
        at.button(key="btn_analyze_text").click().run()

        assert not at.exception
        md = "\n".join((m.value or "") for m in at.markdown)
        assert "paparan cairan" in md.lower()
        assert "Coba adaptor/kabel daya lain" not in md
        assert "Bukan DiagnosisTidak" not in md
        # dua label tampil terpisah
        assert "Bukan Diagnosis" in md and "Tidak Dipakai UCS" in md
        assert "</span> <span" in md
