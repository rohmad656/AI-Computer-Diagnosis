"""Test untuk Knowledge Proposal Queue."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from core.knowledge_proposals import (
    KnowledgeProposal,
    KnowledgeProposalQueue,
    KnowledgeProposalQueue,
    create_proposal_from_guidance,
    PROPOSAL_STATUS_VALUES,
)
from core.research_engine import Citation
from core.research_models import UNKNOWN


class TestKnowledgeProposalModel:
    """Test model KnowledgeProposal."""

    def test_create_proposal_minimal(self):
        """Proposal dapat dibuat dengan field minimal."""
        proposal = KnowledgeProposal(
            title="Test Proposal",
            description="Test description",
        )
        assert proposal.proposal_id
        assert proposal.title == "Test Proposal"
        assert proposal.description == "Test description"
        assert proposal.status == "pending"
        assert proposal.created_at
        assert proposal.updated_at

    def test_proposal_with_all_fields(self):
        """Proposal dapat dibuat dengan semua field."""
        proposal = KnowledgeProposal(
            proposal_id="test-123",
            title="Test",
            description="Desc",
            category="overheating",
            symptoms=["sym_fan_loud_hot"],
            suggested_checks=["Cek kipas"],
            suggested_solutions=["Bersihkan kipas"],
            citations=[{"title": "Test", "url": "https://test.com"}],
            source_type="external_research",
            status="approved",
            review_note="Looks good",
        )
        assert proposal.proposal_id == "test-123"
        assert proposal.category == "overheating"
        assert proposal.status == "approved"
        assert proposal.review_note == "Looks good"

    def test_invalid_status_raises(self):
        """Status tidak valid menimbulkan ValueError."""
        with pytest.raises(ValueError):
            KnowledgeProposal(title="Test", description="Test", status="invalid")

    def test_update_status(self):
        """Mengubah status proposal."""
        proposal = KnowledgeProposal(title="Test", description="Test")
        assert proposal.status == "pending"

        proposal.update_status("approved", "Looks good")
        assert proposal.status == "approved"
        assert proposal.review_note == "Looks good"
        assert proposal.updated_at != proposal.created_at

    def test_invalid_status_update_raises(self):
        """Mengubah ke status invalid menimbulkan ValueError."""
        proposal = KnowledgeProposal(title="Test", description="Test")
        with pytest.raises(ValueError):
            proposal.update_status("invalid")

    def test_as_dict_serialization(self):
        """Serialisasi ke dict berfungsi."""
        proposal = KnowledgeProposal(
            proposal_id="test-123",
            title="Test",
            description="Desc",
            status="approved",
        )
        d = proposal.as_dict()
        assert d["proposal_id"] == "test-123"
        assert d["title"] == "Test"
        assert d["status"] == "approved"
        assert "created_at" in d
        assert "updated_at" in d

    def test_from_dict_deserialization(self):
        """Deserialisasi dari dict berfungsi."""
        data = {
            "proposal_id": "test-456",
            "title": "From Dict",
            "description": "Test",
            "status": "approved",
            "review_note": "OK",
        }
        proposal = KnowledgeProposal.from_dict(data)
        assert proposal.proposal_id == "test-456"
        assert proposal.title == "From Dict"
        assert proposal.status == "approved"
        assert proposal.review_note == "OK"


class TestKnowledgeProposalQueue:
    """Test KnowledgeProposalQueue storage."""

    def _make_queue(self):
        """Buat queue dengan temporary file."""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            temp_path = Path(f.name)
        queue = KnowledgeProposalQueue(storage_path=temp_path)
        return queue, temp_path

    def test_add_and_get(self):
        """Menambah dan mengambil proposal."""
        queue, temp_path = self._make_queue()
        try:
            proposal = KnowledgeProposal(title="Test", description="Test")
            pid = queue.add(proposal)

            retrieved = queue.get(pid)
            assert retrieved is not None
            assert retrieved.proposal_id == pid
            assert retrieved.title == "Test"
        finally:
            temp_path.unlink(missing_ok=True)

    def test_duplicate_id_raises(self):
        """Menambah proposal dengan ID duplikat menimbulkan error."""
        queue, temp_path = self._make_queue()
        try:
            proposal = KnowledgeProposal(proposal_id="dup-123", title="Test 1", description="1")
            queue.add(proposal)
            with pytest.raises(ValueError):
                queue.add(KnowledgeProposal(proposal_id="dup-123", title="Test 2", description="2"))
        finally:
            temp_path.unlink(missing_ok=True)

    def test_get_all_sorted_by_created(self):
        """get_all mengembalikan proposal terurut dari terbaru."""
        queue, temp_path = self._make_queue()
        try:
            p1 = KnowledgeProposal(title="First", description="1")
            p2 = KnowledgeProposal(title="Second", description="2")
            p3 = KnowledgeProposal(title="Third", description="3")
            queue.add(p1)
            queue.add(p2)
            queue.add(p3)

            all_proposals = queue.get_all()
            assert len(all_proposals) == 3
            assert all_proposals[0].title == "Third"
            assert all_proposals[1].title == "Second"
            assert all_proposals[2].title == "First"
        finally:
            temp_path.unlink(missing_ok=True)

    def test_get_by_status(self):
        """Filter by status berfungsi."""
        queue, temp_path = self._make_queue()
        try:
            p1 = KnowledgeProposal(title="P1", description="1")
            p2 = KnowledgeProposal(title="P2", description="2", status="approved")
            p3 = KnowledgeProposal(title="P3", description="3", status="rejected")
            queue.add(p1)
            queue.add(p2)
            queue.add(p3)

            pending = queue.get_by_status("pending")
            approved = queue.get_by_status("approved")
            rejected = queue.get_by_status("rejected")

            assert len(pending) == 1
            assert len(approved) == 1
            assert len(rejected) == 1
        finally:
            temp_path.unlink(missing_ok=True)

    def test_update_proposal(self):
        """Update proposal berfungsi."""
        queue, temp_path = self._make_queue()
        try:
            proposal = KnowledgeProposal(title="Original", description="Desc")
            queue.add(proposal)

            updated = queue.update(proposal.proposal_id, title="Updated", status="approved")
            assert updated is not None
            assert updated.title == "Updated"
            assert updated.status == "approved"
            assert updated.updated_at != updated.created_at
        finally:
            temp_path.unlink(missing_ok=True)

    def test_update_nonexistent_returns_none(self):
        """Update proposal yang tidak ada mengembalikan None."""
        queue, temp_path = self._make_queue()
        try:
            result = queue.update("nonexistent", title="New")
            assert result is None
        finally:
            temp_path.unlink(missing_ok=True)

    def test_update_status(self):
        """Update status proposal."""
        queue, temp_path = self._make_queue()
        try:
            proposal = KnowledgeProposal(title="Test", description="Test")
            queue.add(proposal)

            updated = queue.update_status(proposal.proposal_id, "approved", "Looks good")
            assert updated is not None
            assert updated.status == "approved"
            assert updated.review_note == "Looks good"
        finally:
            temp_path.unlink(missing_ok=True)

    def test_invalid_status_update_raises(self):
        """Update ke status invalid menimbulkan ValueError."""
        queue, temp_path = self._make_queue()
        try:
            proposal = KnowledgeProposal(title="Test", description="Test")
            queue.add(proposal)
            with pytest.raises(ValueError):
                queue.update_status(proposal.proposal_id, "invalid")
        finally:
            temp_path.unlink(missing_ok=True)

    def test_delete_proposal(self):
        """Menghapus proposal."""
        queue, temp_path = self._make_queue()
        try:
            proposal = KnowledgeProposal(title="To Delete", description="Del")
            queue.add(proposal)
            pid = proposal.proposal_id

            assert queue.delete(pid) is True
            assert queue.get(pid) is None
            assert queue.delete(pid) is False
        finally:
            temp_path.unlink(missing_ok=True)

    def test_get_stats(self):
        """Statistik proposal per status."""
        queue, temp_path = self._make_queue()
        try:
            queue.add(KnowledgeProposal(title="P1", description="1", status="pending"))
            queue.add(KnowledgeProposal(title="P2", description="2", status="approved"))
            queue.add(KnowledgeProposal(title="P3", description="3", status="rejected"))

            stats = queue.get_stats()
            assert stats["pending"] == 1
            assert stats["approved"] == 1
            assert stats["rejected"] == 1
            assert stats["needs_revision"] == 0
            assert stats["total"] == 3
        finally:
            temp_path.unlink(missing_ok=True)

    def test_persistence_across_instances(self):
        """Data tersimpan dan bisa dimuat ulang."""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            temp_path = Path(f.name)

        try:
            queue1 = KnowledgeProposalQueue(storage_path=temp_path)
            proposal = KnowledgeProposal(title="Persistent", description="Test")
            queue1.add(proposal)
            pid = proposal.proposal_id

            queue2 = KnowledgeProposalQueue(storage_path=temp_path)
            loaded = queue2.get(pid)
            assert loaded is not None
            assert loaded.title == "Persistent"
        finally:
            temp_path.unlink(missing_ok=True)

    def test_corrupted_file_handled(self):
        """File JSON rusak ditangani dengan aman."""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
            f.write("{ invalid json }")
            temp_path = Path(f.name)

        queue = KnowledgeProposalQueue(storage_path=temp_path)
        assert queue.get_all() == []

        temp_path.unlink(missing_ok=True)


class TestCreateProposalFromGuidance:
    """Test pembuatan proposal dari GuidanceResult."""

    def _make_guidance_result(self, knowledge_status=UNKNOWN, with_citations=True):
        """Buat GuidanceResult mock."""
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance
        from core.research_provider import ResearchResult, ResearchResultStatus

        assessment = LocalKnowledgeAssessment(
            knowledge_status="unknown",
            original_text="laptop tidak menyala",
            related_categories=["power"],
            matched_symptom_ids=[],
        )

        offline = OfflineGuidance(
            summary="Masalah daya",
            checks=["Cek adaptor", "Cek baterai"],
            solutions=["Ganti adaptor", "Cek outlet"],
        )

        citations = []
        if with_citations:
            from core.research_engine import Citation
            citations = [
                Citation(
                    title="Troubleshooting Power Issues",
                    source_name="Microsoft Support",
                    source_domain="support.microsoft.com",
                    url="https://support.microsoft.com/power-issues",
                    snippet="Steps to troubleshoot power issues",
                    confidence="medium",
                )
            ]

        from core.research_provider import ResearchResult, ResearchResultStatus
        research = ResearchResult(
            status=ResearchResultStatus.SUCCESS,
            query="laptop tidak menyala",
            provider_name="official_docs",
            results=[],
        )

        from core.research_engine import GuidanceResult
        return GuidanceResult(
            knowledge_status="unknown",
            local_assessment=offline_guidance,  # This should be LocalKnowledgeAssessment
            offline_guidance=offline,
            research_result=None,
            citations=[],
        )

    def test_create_proposal_from_guidance_basic(self):
        """Membuat proposal dari assessment unknown."""
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance
        from core.knowledge_proposals import create_proposal_from_guidance

        assessment = LocalKnowledgeAssessment(
            knowledge_status="unknown",
            original_text="laptop tidak mau menyala",
            related_categories=["power"],
        )
        offline = OfflineGuidance(
            summary="Masalah daya",
            checks=["Cek adaptor", "Cek baterai"],
            solutions=["Ganti adaptor", "Cek outlet"],
        )

        # Mock GuidanceResult-like object
        class MockGuidanceResult:
            def __init__(self):
                self.knowledge_status = "unknown"
                self.local_assessment = LocalKnowledgeAssessment(
                    knowledge_status="unknown",
                    original_text="laptop tidak mau menyala",
                    related_categories=["power"],
                )
                self.offline_guidance = OfflineGuidance(
                    summary="Masalah daya",
                    checks=["Cek adaptor", "Cek baterai"],
                    solutions=["Ganti adaptor", "Cek outlet"],
                )
                self.citations = []

        guidance = _MockGuidanceResult()
        proposal = create_proposal_from_guidance(guidance)

        assert proposal.title.startswith("Usulan:")
        assert "laptop tidak mau menyala" in proposal.description
        assert "power" in proposal.category
        assert "Cek adaptor" in proposal.suggested_checks
        assert "Ganti adaptor" in proposal.suggested_solutions
        assert proposal.status == "pending"

    def test_proposal_includes_citations_when_available(self):
        """Proposal menyertakan citations jika tersedia."""
        from core.research_engine import Citation
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance

        class MockGuidanceResult:
            def __init__(self):
                self.knowledge_status = "partial"
                self.local_assessment = LocalKnowledgeAssessment(
                    knowledge_status="partial",
                    original_text="laptop panas",
                    related_categories=["overheating"],
                )
                self.offline_guidance = OfflineGuidance(
                    summary="Overheating",
                    checks=["Cek kipas"],
                    solutions=["Bersihkan kipas"],
                )
                self.citations = [
                    Citation(
                        title="Overheating Fix",
                        source_name="Microsoft Learn",
                        source_domain="learn.microsoft.com",
                        url="https://learn.microsoft.com/overheating",
                        snippet="How to fix overheating",
                        confidence="medium",
                    )
                ]

        guidance = MockGuidanceResult()
        proposal = create_proposal_from_guidance(MockGuidanceResult())

        assert len(proposal.citations) == 1
        assert proposal.citations[0]["title"] == "Overheating Fix"
        assert proposal.citations[0]["source_name"] == "Microsoft Learn"


# Mock class for testing
class _MockGuidanceResult:
    def __init__(self):
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance
        self.knowledge_status = "unknown"
        self.local_assessment = LocalKnowledgeAssessment(
            knowledge_status="unknown",
            original_text="laptop tidak mau menyala",
            related_categories=["power"],
        )
        self.offline_guidance = OfflineGuidance(
            summary="Masalah daya",
            checks=["Cek adaptor", "Cek baterai"],
            solutions=["Ganti adaptor", "Cek outlet"],
        )
        self.citations = []


class TestIntegration:
    """Test integrasi dengan Guidance Engine."""

    def test_create_proposal_from_guidance_result(self):
        """Membuat proposal dari GuidanceResult engine."""
        from core.research_engine import create_guidance_engine
        from core.knowledge_proposals import create_proposal_from_guidance
        from core.knowledge_base import load_symptoms, load_diagnostic_tests
        from core.research_official_docs import create_official_docs_provider

        symptoms_data = load_symptoms()
        tests_data = load_diagnostic_tests()
        symptoms = {s["id"]: s for s in symptoms_data["symptoms"]}
        categories = {c["id"]: c for c in symptoms_data["categories"]}
        tests = {t["id"]: t for t in tests_data["tests"]}

        provider = create_official_docs_provider(enabled=True)
        engine = create_guidance_engine(
            symptoms={s["id"]: s for s in load_symptoms()["symptoms"]},
            categories={c["id"]: c for c in load_symptoms()["categories"]},
            tests={t["id"]: t for t in tests_data["tests"]},
            external_provider=create_official_docs_provider(enabled=True),
        )

        result = engine.build_guidance("laptop tidak mau menyala", "", enable_external_research=False)

        # result should be a GuidanceResult
        from core.knowledge_proposals import create_proposal_from_guidance
        proposal = create_proposal_from_guidance(result)

        assert proposal.title.startswith("Usulan:")
        assert proposal.status == "pending"
        assert proposal.source_type == "local_guidance"

    def test_citation_inclusion_when_available(self):
        """Citations ikut tersimpan saat tersedia."""
        from core.research_engine import Citation
        from core.research_models import LocalKnowledgeAssessment, OfflineGuidance
        from core.knowledge_proposals import create_proposal_from_guidance

        class MockGuidanceResult:
            def __init__(self):
                self.knowledge_status = "partial"
                self.local_assessment = LocalKnowledgeAssessment(
                    knowledge_status="partial",
                    original_text="laptop panas",
                    related_categories=["overheating"],
                )
                self.offline_guidance = OfflineGuidance(
                    summary="Overheating",
                    checks=["Cek kipas"],
                    solutions=["Bersihkan kipas"],
                )
                self.citations = [
                    {
                        "title": "Overheating Fix",
                        "source_name": "Microsoft Learn",
                        "source_domain": "learn.microsoft.com",
                        "url": "https://learn.microsoft.com/overheating",
                        "snippet": "Steps to fix overheating",
                        "confidence": "medium",
                    }
                ]

        proposal = create_proposal_from_guidance(MockGuidanceResult())
        assert len(proposal.citations) == 1
        assert proposal.citations[0]["title"] == "Overheating Fix"
        assert proposal.source_type == "external_research"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])