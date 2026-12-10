"""Test storage hardening, UI integration, dan isolasi Knowledge Proposal Queue."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.knowledge_proposals import (
    KnowledgeProposal,
    KnowledgeProposalQueue,
    ProposalStorageError,
    create_proposal_from_guidance,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# E. Storage Hardening
# ---------------------------------------------------------------------------
class TestStorageHardening:
    """File rusak/gagal dibaca tidak boleh tertimpa dan memblokir mutasi."""

    def test_corrupt_file_is_not_overwritten(self, tmp_path):
        path = tmp_path / "proposals.json"
        corrupt = "{ ini bukan json valid "
        path.write_text(corrupt, encoding="utf-8")

        queue = KnowledgeProposalQueue(storage_path=path)
        assert queue.is_writable is False
        assert queue.storage_error

        with pytest.raises(ProposalStorageError):
            queue.add(KnowledgeProposal(title="X", description="Y"))

        assert path.read_text(encoding="utf-8") == corrupt

    def test_mutations_blocked_when_corrupt(self, tmp_path):
        path = tmp_path / "proposals.json"
        path.write_text("{bad", encoding="utf-8")
        queue = KnowledgeProposalQueue(storage_path=path)

        with pytest.raises(ProposalStorageError):
            queue.add(KnowledgeProposal(title="A", description="a"))
        with pytest.raises(ProposalStorageError):
            queue.update_status("apa-saja", "approved")
        with pytest.raises(ProposalStorageError):
            queue.delete("apa-saja")

    def test_original_file_intact_after_failed_op(self, tmp_path):
        path = tmp_path / "proposals.json"
        original = "[1, 2, 3]"
        path.write_text(original, encoding="utf-8")

        queue = KnowledgeProposalQueue(storage_path=path)
        assert queue.storage_error
        with pytest.raises(ProposalStorageError):
            queue.add(KnowledgeProposal(title="A", description="a"))

        assert path.read_text(encoding="utf-8") == original

    def test_oserror_on_read(self, tmp_path):
        path = tmp_path / "as_directory.json"
        path.mkdir()
        queue = KnowledgeProposalQueue(storage_path=path)

        assert queue.is_writable is False
        assert queue.storage_error
        assert "tidak dapat dibaca" in queue.storage_error

    def test_oserror_on_write_rolls_back(self, tmp_path, monkeypatch):
        path = tmp_path / "proposals.json"
        queue = KnowledgeProposalQueue(storage_path=path)
        queue.add(KnowledgeProposal(title="Keep", description="keep"))
        original = path.read_text(encoding="utf-8")

        import core.knowledge_proposals as kp

        def _boom(*args, **kwargs):
            raise OSError("disk penuh")

        monkeypatch.setattr(kp.json, "dump", _boom)
        with pytest.raises(OSError):
            queue.add(KnowledgeProposal(title="Baru", description="baru"))

        # rollback in-memory
        assert all(p.title != "Baru" for p in queue.get_all())
        # file di disk tetap utuh
        assert path.read_text(encoding="utf-8") == original

    def test_persistence_after_restart(self, tmp_path):
        path = tmp_path / "proposals.json"
        q1 = KnowledgeProposalQueue(storage_path=path)
        proposal = KnowledgeProposal(title="Persist", description="d")
        q1.add(proposal)
        q1.update_status(proposal.proposal_id, "approved", "catatan ok")

        q2 = KnowledgeProposalQueue(storage_path=path)
        loaded = q2.get(proposal.proposal_id)
        assert loaded is not None
        assert loaded.status == "approved"
        assert loaded.review_note == "catatan ok"

    def test_empty_file_is_not_corruption(self, tmp_path):
        path = tmp_path / "proposals.json"
        path.write_text("", encoding="utf-8")
        queue = KnowledgeProposalQueue(storage_path=path)

        assert queue.is_writable is True
        queue.add(KnowledgeProposal(title="A", description="a"))
        assert queue.get_stats()["total"] == 1


# ---------------------------------------------------------------------------
# D. UI Integration (headless AppTest)
# ---------------------------------------------------------------------------
def _make_ui_queue(tmp_path, monkeypatch, name="ui.json"):
    import core.knowledge_proposals as kp

    queue = KnowledgeProposalQueue(storage_path=tmp_path / name)
    queue.add(
        KnowledgeProposal(
            title="Alfa",
            description="Deskripsi alfa",
            category="power",
            symptoms=["s1"],
            suggested_checks=["cek kabel"],
        )
    )
    queue.add(
        KnowledgeProposal(
            title="Beta",
            description="Deskripsi beta",
            status="approved",
            review_note="lama",
        )
    )
    queue.add(
        KnowledgeProposal(title="Gama", description="Deskripsi gama", status="rejected")
    )
    monkeypatch.setattr(kp, "QUEUE_FOR_TEST", queue, raising=False)
    return queue


def _run_queue_section():
    from streamlit.testing.v1 import AppTest

    script = (
        "import core.knowledge_proposals as kp\n"
        "import app\n"
        "app.render_proposal_queue_section(kp.QUEUE_FOR_TEST)\n"
    )
    return AppTest.from_string(script, default_timeout=180).run()


class TestProposalQueueUI:
    def test_renders_stats_and_list(self, tmp_path, monkeypatch):
        _make_ui_queue(tmp_path, monkeypatch)
        at = _run_queue_section()

        assert not at.exception
        labels = {m.label: m.value for m in at.metric}
        assert labels["Total"] == "3"
        assert labels["Pending"] == "1"
        assert labels["Approved"] == "1"
        assert labels["Rejected"] == "1"
        assert any("| Judul |" in (m.value or "") for m in at.markdown)

    def test_filter_by_status(self, tmp_path, monkeypatch):
        _make_ui_queue(tmp_path, monkeypatch)
        at = _run_queue_section()

        at.selectbox(key="proposal_filter_status").set_value("approved").run()
        assert not at.exception
        table = next(m.value for m in at.markdown if "| Judul |" in (m.value or ""))
        assert "Beta" in table
        assert "Alfa" not in table

    def test_detail_shows_review_note_and_fields(self, tmp_path, monkeypatch):
        queue = _make_ui_queue(tmp_path, monkeypatch)
        at = _run_queue_section()

        beta_id = next(p.proposal_id for p in queue.get_all() if p.title == "Beta")
        at.selectbox(key="proposal_selected_id").set_value(beta_id).run()

        assert not at.exception
        assert at.text_area(key=f"proposal_review_note_{beta_id}").value == "lama"
        assert any("Deskripsi beta" in (m.value or "") for m in at.markdown)

    def test_approve_reject_revision_persist_note(self, tmp_path, monkeypatch):
        queue = _make_ui_queue(tmp_path, monkeypatch)
        alfa_id = next(p.proposal_id for p in queue.get_all() if p.title == "Alfa")
        at = _run_queue_section()

        at.selectbox(key="proposal_selected_id").set_value(alfa_id).run()
        at.text_area(key=f"proposal_review_note_{alfa_id}").set_value("sudah dicek").run()
        at.button(key=f"btn_proposal_approve_{alfa_id}").click().run()

        assert not at.exception
        assert [s.value for s in at.success]
        assert queue.get(alfa_id).status == "approved"
        assert queue.get(alfa_id).review_note == "sudah dicek"

        at.button(key=f"btn_proposal_revision_{alfa_id}").click().run()
        assert queue.get(alfa_id).status == "needs_revision"

        at.button(key=f"btn_proposal_reject_{alfa_id}").click().run()
        assert queue.get(alfa_id).status == "rejected"

        # persistence: instance baru membaca dari disk
        reloaded = KnowledgeProposalQueue(storage_path=queue.storage_path)
        assert reloaded.get(alfa_id).status == "rejected"
        assert reloaded.get(alfa_id).review_note == "sudah dicek"


def _save_script(with_guidance: bool) -> str:
    base = (
        "import streamlit as st\n"
        "import core.knowledge_proposals as kp\n"
        "import app\n"
    )
    if with_guidance:
        base += (
            'st.session_state["research_assessment"] = {\n'
            '    "knowledge_status": "unknown",\n'
            '    "original_text": "laptop tidak menyala",\n'
            '    "matched_symptom_ids": [],\n'
            '    "related_categories": ["power"],\n'
            '    "explanation": "Tidak dikenali",\n'
            "}\n"
            'st.session_state["research_status"] = "unknown"\n'
            'st.session_state["research_guidance"] = {"checks": ["cek adaptor"], "solutions": ["ganti adaptor"]}\n'
            'st.session_state["research_citations"] = []\n'
        )
    base += "app.render_save_proposal_button(kp.QUEUE_FOR_SAVE)\n"
    return base


def _run_save_button(tmp_path, monkeypatch, with_guidance=True):
    import core.knowledge_proposals as kp
    from streamlit.testing.v1 import AppTest

    queue = KnowledgeProposalQueue(storage_path=tmp_path / "save.json")
    monkeypatch.setattr(kp, "QUEUE_FOR_SAVE", queue, raising=False)
    at = AppTest.from_string(_save_script(with_guidance), default_timeout=180).run()
    return at, queue


class TestSaveProposalButton:
    def test_hidden_without_guidance(self, tmp_path, monkeypatch):
        at, queue = _run_save_button(tmp_path, monkeypatch, with_guidance=False)
        assert not at.exception
        assert not any(b.label == "Simpan sebagai Proposal Pengetahuan" for b in at.button)
        assert queue.get_stats()["total"] == 0

    def test_does_not_auto_save_on_render(self, tmp_path, monkeypatch):
        at, queue = _run_save_button(tmp_path, monkeypatch, with_guidance=True)
        assert not at.exception
        assert any(b.label == "Simpan sebagai Proposal Pengetahuan" for b in at.button)
        assert queue.get_stats()["total"] == 0

    def test_explicit_click_saves(self, tmp_path, monkeypatch):
        at, queue = _run_save_button(tmp_path, monkeypatch, with_guidance=True)
        at.button(key="btn_save_proposal").click().run()

        assert not at.exception
        assert queue.get_stats()["total"] == 1
        assert [s.value for s in at.success]

    def test_no_duplicate_on_repeat_click(self, tmp_path, monkeypatch):
        at, queue = _run_save_button(tmp_path, monkeypatch, with_guidance=True)
        at.button(key="btn_save_proposal").click().run()
        at.button(key="btn_save_proposal").click().run()

        assert queue.get_stats()["total"] == 1
        assert [w.value for w in at.warning]


class TestFullAppIntegration:
    def test_app_renders_queue_and_does_not_autosave(self, tmp_path, monkeypatch):
        import core.knowledge_proposals as kp
        from streamlit.testing.v1 import AppTest

        queue = KnowledgeProposalQueue(storage_path=tmp_path / "app.json")
        queue.add(KnowledgeProposal(title="Delta", description="d"))
        monkeypatch.setattr(kp, "_default_queue", queue, raising=False)

        at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=240).run()

        assert not at.exception
        assert not at.error
        assert any(m.label == "Total" for m in at.metric)
        # tidak ada proposal yang ditambahkan otomatis
        assert queue.get_stats()["total"] == 1
        # flag default False -> tombol simpan tidak tampil
        assert not any(
            b.label == "Simpan sebagai Proposal Pengetahuan" for b in at.button
        )


# ---------------------------------------------------------------------------
# G. Isolasi UCS & Knowledge Base
# ---------------------------------------------------------------------------
class TestIsolation:
    def test_core_engines_do_not_import_knowledge_proposals(self):
        for rel in ("core/ucs.py", "core/diagnosis.py", "core/knowledge_base.py"):
            text = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
            assert "knowledge_proposal" not in text, rel

    def test_approved_proposal_not_added_to_knowledge_base(self, tmp_path):
        from core.knowledge_base import load_symptoms

        before = {s["id"] for s in load_symptoms()["symptoms"]}
        queue = KnowledgeProposalQueue(storage_path=tmp_path / "iso.json")
        proposal = KnowledgeProposal(title="Usulan Baru", description="d")
        queue.add(proposal)
        queue.update_status(proposal.proposal_id, "approved")
        after = {s["id"] for s in load_symptoms()["symptoms"]}

        assert before == after
        assert queue.get(proposal.proposal_id).status == "approved"

    def test_guidance_proposal_defaults_pending(self):
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance

        class _Mock:
            knowledge_status = "unknown"
            local_assessment = LocalKnowledgeAssessment(
                knowledge_status="unknown",
                original_text="layar biru",
                related_categories=["driver_software"],
            )
            offline_guidance = OfflineGuidance(
                summary="layar biru", checks=["cek driver"], solutions=["update driver"]
            )
            citations = []

        proposal = create_proposal_from_guidance(_Mock())
        assert proposal.status == "pending"
