"""Test integrasi terkontrol Knowledge Proposal -> Knowledge Base (Tahap 3.7)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import core.knowledge_integration as ki
from core.knowledge_proposals import KnowledgeProposal

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def _proposal(**overrides) -> KnowledgeProposal:
    base = dict(
        proposal_id="prop-valid-1",
        title="Overheating ekstrem saat rendering",
        description=(
            "Laptop mati mendadak dan sangat panas saat menjalankan rendering video. "
            "Penyebab spesifik belum dapat dipastikan tanpa pemeriksaan."
        ),
        category="overheating",
        symptoms=["sym_fan_loud_hot"],
        suggested_checks=["Cek suhu CPU/GPU", "Periksa putaran kipas"],
        suggested_solutions=["Bersihkan kipas dan heatsink", "Ganti pasta termal"],
        status="approved",
    )
    base.update(overrides)
    return KnowledgeProposal(**base)


@pytest.fixture
def tmp_kb(tmp_path):
    """Salinan KB di direktori sementara (tidak menyentuh data asli)."""
    for name in ("symptoms.json", "diagnostic_tests.json", "test_cases.json"):
        shutil.copy2(DATA_DIR / name, tmp_path / name)
    return {
        "dir": tmp_path,
        "symptoms": tmp_path / "symptoms.json",
        "integrations": tmp_path / "knowledge_integrations.json",
        "backups": tmp_path / "backups",
        "tests": tmp_path / "diagnostic_tests.json",
    }


def _symptom_ids(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [s["id"] for s in data["symptoms"]]


# ---------------------------------------------------------------------------
# Status gate
# ---------------------------------------------------------------------------
class TestStatusGate:
    @pytest.mark.parametrize("status", ["pending", "needs_revision", "rejected"])
    def test_non_approved_cannot_integrate(self, tmp_kb, status):
        before = tmp_kb["symptoms"].read_bytes()
        result = ki.integrate_proposal(
            _proposal(status=status),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert result["success"] is False
        assert result["stage"] == "validation"
        assert tmp_kb["symptoms"].read_bytes() == before

    def test_approved_can_preview(self, tmp_kb):
        preview = ki.build_integration_preview(
            _proposal(), symptoms_path=tmp_kb["symptoms"], integrations_path=tmp_kb["integrations"]
        )
        assert preview["valid"] is True
        assert "overheating" in preview["categories"]
        assert preview["proposed_symptom"]["id"].startswith("sym_integrated_")
        assert preview["proposed_symptom"]["related_categories"] == ["overheating"]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
class TestValidation:
    def test_incomplete_rejected(self, tmp_kb):
        proposal = _proposal(
            category="", symptoms=[], suggested_checks=[], suggested_solutions=[]
        )
        preview = ki.build_integration_preview(
            proposal, symptoms_path=tmp_kb["symptoms"], integrations_path=tmp_kb["integrations"]
        )
        assert preview["valid"] is False
        assert preview["incomplete"]
        result = ki.integrate_proposal(
            proposal,
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert result["success"] is False

    def test_unknown_symptom_reference_rejected(self, tmp_kb):
        preview = ki.build_integration_preview(
            _proposal(symptoms=["sym_tidak_ada"]),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
        )
        assert preview["valid"] is False
        assert any("sym_tidak_ada" in issue for issue in preview["issues"])

    def test_definitive_claim_rejected(self, tmp_kb):
        preview = ki.build_integration_preview(
            _proposal(description="Komponen pasti rusak dan wajib diganti."),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
        )
        assert preview["valid"] is False

    def test_duplicate_detected(self, tmp_kb):
        data = json.loads(tmp_kb["symptoms"].read_text(encoding="utf-8"))
        data["symptoms"].append(
            {
                "id": "sym_existing_dup",
                "name": _proposal().title,
                "description": "gejala lama berbeda",
                "related_categories": ["overheating"],
            }
        )
        tmp_kb["symptoms"].write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        preview = ki.build_integration_preview(
            _proposal(), symptoms_path=tmp_kb["symptoms"], integrations_path=tmp_kb["integrations"]
        )
        assert preview["valid"] is False
        assert preview["duplicates"]


# ---------------------------------------------------------------------------
# Integration + data integrity
# ---------------------------------------------------------------------------
class TestIntegration:
    def test_integration_writes_valid_symptom(self, tmp_kb):
        result = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert result["success"] is True
        assert result["symptom_id"] in _symptom_ids(tmp_kb["symptoms"])

        data = json.loads(tmp_kb["symptoms"].read_text(encoding="utf-8"))
        sym = next(s for s in data["symptoms"] if s["id"] == result["symptom_id"])
        assert sym["related_categories"] == ["overheating"]
        assert sym["source"] == ki.INTEGRATED_SOURCE
        assert sym["proposal_id"] == "prop-valid-1"
        assert sym["integrated_checks"]
        assert sym["integrated_solutions"]

        # struktur KB tetap valid
        ki._validate_symptoms_structure(data)

    def test_repeated_integration_no_duplicate(self, tmp_kb):
        first = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        count_after_first = len(_symptom_ids(tmp_kb["symptoms"]))
        second = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert first["success"] is True
        assert second["success"] is False
        assert len(_symptom_ids(tmp_kb["symptoms"])) == count_after_first

    def test_write_failure_preserves_data(self, tmp_kb, monkeypatch):
        before = tmp_kb["symptoms"].read_bytes()

        def _boom(*args, **kwargs):
            raise OSError("disk penuh")

        monkeypatch.setattr(ki, "_atomic_write_json", _boom)
        result = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
            journal_path=tmp_kb["dir"] / "knowledge_integration.journal.json",
            lock_path=tmp_kb["dir"] / "knowledge_integration.lock",
        )
        assert result["success"] is False
        assert tmp_kb["symptoms"].read_bytes() == before

    def test_log_write_failure_rolls_back_kb(self, tmp_kb, monkeypatch):
        before = tmp_kb["symptoms"].read_bytes()
        real_write = ki._atomic_write_json

        def flaky(path, data):
            # raise only on integration log write (integrations.json)
            if Path(path) == tmp_kb["integrations"]:
                raise OSError("gagal tulis log")
            return real_write(path, data)

        monkeypatch.setattr(ki, "_atomic_write_json", flaky)
        result = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
            journal_path=tmp_kb["dir"] / "knowledge_integration.journal.json",
            lock_path=tmp_kb["dir"] / "knowledge_integration.lock",
        )
        assert result["success"] is False
        assert result["stage"] == "log"
        assert tmp_kb["symptoms"].read_bytes() == before

    def test_backup_created_and_not_overwritten(self, tmp_kb):
        r1 = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        r2 = ki.integrate_proposal(
            _proposal(
                proposal_id="prop-valid-2",
                title="Overheating kedua",
                description="Keluhan kedua: suhu tinggi berbeda saat bermain game berat.",
            ),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert r1["success"] and r2["success"]
        assert Path(r1["backup_path"]).exists()
        assert Path(r2["backup_path"]).exists()
        assert r1["backup_path"] != r2["backup_path"]

    def test_history_preserved(self, tmp_kb):
        proposal = _proposal()
        snapshot = proposal.as_dict()
        ki.integrate_proposal(
            proposal,
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        # proposal tidak diubah (status tetap approved, isi tetap)
        assert proposal.as_dict() == snapshot
        assert proposal.status == "approved"

    def test_real_kb_not_modified_by_tmp_integration(self, tmp_kb):
        real_before = (DATA_DIR / "symptoms.json").read_bytes()
        ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert (DATA_DIR / "symptoms.json").read_bytes() == real_before


# ---------------------------------------------------------------------------
# Rupiah vs cost UCS separation
# ---------------------------------------------------------------------------
class TestCostSeparation:
    def test_integration_does_not_touch_diagnostic_tests(self, tmp_kb):
        before = tmp_kb["tests"].read_bytes()
        result = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert result["success"] is True
        assert tmp_kb["tests"].read_bytes() == before

        data = json.loads(tmp_kb["symptoms"].read_text(encoding="utf-8"))
        sym = next(s for s in data["symptoms"] if s["id"] == result["symptom_id"])
        assert "cost" not in sym
        assert "estimated_cost" not in sym
        assert "harga" not in sym

        tests = json.loads(tmp_kb["tests"].read_text(encoding="utf-8"))
        assert all(isinstance(t["cost"], int) and 0 <= t["cost"] <= 5 for t in tests["tests"])


# ---------------------------------------------------------------------------
# Knowledge Base read-back + UCS usage
# ---------------------------------------------------------------------------
class TestKnowledgeBaseReadBack:
    def _patch_data_dir(self, monkeypatch, tmp_kb):
        import core.knowledge_base as kbmod

        monkeypatch.setattr(kbmod, "DATA_DIR", tmp_kb["dir"])

    def test_integrated_symptom_read_by_kb_and_diagnosis(self, tmp_kb, monkeypatch):
        result = ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        assert result["success"] is True
        self._patch_data_dir(monkeypatch, tmp_kb)

        from core.knowledge_base import load_symptoms, validate_knowledge_base

        ids = [s["id"] for s in load_symptoms()["symptoms"]]
        assert result["symptom_id"] in ids
        assert validate_knowledge_base()["valid"] is True

        from core.diagnosis import get_next_recommended_test, initialize_diagnosis

        state = initialize_diagnosis([result["symptom_id"]])
        assert state.possible_categories == frozenset({"overheating"})
        nxt = get_next_recommended_test(state)
        assert nxt is not None
        assert nxt["category"] == "overheating"
        assert isinstance(nxt["cost"], int)

    def test_old_ucs_diagnosis_still_works(self, tmp_kb, monkeypatch):
        ki.integrate_proposal(
            _proposal(),
            symptoms_path=tmp_kb["symptoms"],
            integrations_path=tmp_kb["integrations"],
            backup_dir=tmp_kb["backups"],
        )
        self._patch_data_dir(monkeypatch, tmp_kb)

        from core.diagnosis import get_next_recommended_test, initialize_diagnosis

        state = initialize_diagnosis(["sym_fan_loud_hot"])
        assert state.possible_categories == frozenset({"overheating"})
        nxt = get_next_recommended_test(state)
        assert nxt is not None and nxt["id"] == "test_cpu_gpu_temp"


# ---------------------------------------------------------------------------
# Existing features / flags
# ---------------------------------------------------------------------------
class TestExistingFeatures:
    def test_real_knowledge_base_still_valid(self):
        from core.knowledge_base import validate_knowledge_base

        assert validate_knowledge_base()["valid"] is True

    def test_research_flag_still_off(self):
        from app import ENABLE_RESEARCH_GUIDANCE

        assert ENABLE_RESEARCH_GUIDANCE is False

    def test_old_approved_proposal_not_auto_integrated(self):
        # Proposal approved lama (830083e5) tidak lengkap -> tidak boleh terintegrasi otomatis.
        # Modul ini tidak pernah dipanggil otomatis; pastikan tidak ada log integrasi nyata
        # yang dibuat tanpa aksi eksplisit dalam test ini.
        real_log = DATA_DIR / "knowledge_integrations.json"
        if real_log.exists():
            data = json.loads(real_log.read_text(encoding="utf-8"))
            assert "830083e5" not in data or data["830083e5"].get("integrated_at")


# ---------------------------------------------------------------------------
# UI: preview + explicit integration
# ---------------------------------------------------------------------------
class TestIntegrationUI:
    def _run_queue(self, monkeypatch, tmp_kb, proposal):
        import core.knowledge_proposals as kp
        from core.knowledge_proposals import KnowledgeProposalQueue
        from streamlit.testing.v1 import AppTest

        monkeypatch.setattr(ki, "DEFAULT_SYMPTOMS_PATH", tmp_kb["symptoms"])
        monkeypatch.setattr(ki, "DEFAULT_INTEGRATIONS_PATH", tmp_kb["integrations"])
        monkeypatch.setattr(ki, "DEFAULT_BACKUP_DIR", tmp_kb["backups"])
        monkeypatch.setattr(ki, "DEFAULT_JOURNAL_PATH", tmp_kb["dir"] / "knowledge_integration.journal.json")
        monkeypatch.setattr(ki, "DEFAULT_LOCK_PATH", tmp_kb["dir"] / "knowledge_integration.lock")

        queue = KnowledgeProposalQueue(storage_path=tmp_kb["dir"] / "proposals.json")
        queue.add(proposal)
        monkeypatch.setattr(kp, "QUEUE_FOR_TEST", queue, raising=False)

        script = (
            "import app\n"
            "import core.knowledge_proposals as kp\n"
            "app.render_proposal_queue_section(kp.QUEUE_FOR_TEST)\n"
        )
        return AppTest.from_string(script, default_timeout=180).run()

    def test_preview_shown_and_no_auto_integration(self, monkeypatch, tmp_kb):
        before = tmp_kb["symptoms"].read_bytes()
        at = self._run_queue(monkeypatch, tmp_kb, _proposal())

        assert not at.exception
        assert any(
            ex.label == "Preview Integrasi ke Knowledge Base" for ex in at.expander
        )
        md = "\n".join((m.value or "") for m in at.markdown)
        assert "Judul pengetahuan" in md
        assert any(b.label == "Integrasikan ke Knowledge Base" for b in at.button)
        # belum ada penulisan otomatis
        assert tmp_kb["symptoms"].read_bytes() == before

    def test_explicit_click_integrates(self, monkeypatch, tmp_kb):
        at = self._run_queue(monkeypatch, tmp_kb, _proposal())
        before_ids = _symptom_ids(tmp_kb["symptoms"])

        at.button(key="btn_integrate_prop-valid-1").click().run()

        assert not at.exception
        after_ids = _symptom_ids(tmp_kb["symptoms"])
        assert "sym_integrated_prop-valid-1" in after_ids
        assert len(after_ids) == len(before_ids) + 1
        assert tmp_kb["integrations"].exists()
        assert [s.value for s in at.success]

    def test_pending_has_no_integrate_button(self, monkeypatch, tmp_kb):
        at = self._run_queue(monkeypatch, tmp_kb, _proposal(status="pending"))
        assert not any(b.label == "Integrasikan ke Knowledge Base" for b in at.button)
