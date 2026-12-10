"""Model dan penyimpanan Knowledge Proposal Queue.

Modul ini menyediakan model data dan mekanisme penyimpanan untuk usulan
pengetahuan baru yang berasal dari Guidance Engine. Proposal disimpan
secara terpisah dari Knowledge Base dan tidak memengaruhi UCS.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from core.research_engine import Citation


PROPOSAL_STATUS_VALUES = frozenset({
    "pending",
    "approved",
    "needs_revision",
    "rejected",
})


class ProposalStorageError(Exception):
    """Dilempar ketika storage proposal tidak sehat (rusak/gagal dimuat).

    Ketika error ini aktif, operasi mutasi (add/update/update_status/delete)
    ditolak agar data lama pada file tidak tertimpa atau hilang.
    """


@dataclass
class KnowledgeProposal:
    """Usulan pengetahuan baru untuk ditinjau."""

    title: str
    description: str
    proposal_id: str = field(default="")
    category: str = ""
    symptoms: list[str] = field(default_factory=list)
    suggested_checks: list[str] = field(default_factory=list)
    suggested_solutions: list[str] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    source_type: str = "local_guidance"
    status: str = "pending"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    review_note: str = ""

    def __post_init__(self):
        if not self.proposal_id:
            self.proposal_id = str(uuid.uuid4())[:8]
        if self.status not in PROPOSAL_STATUS_VALUES:
            raise ValueError(f"Status tidak valid: {self.status}")

    def as_dict(self) -> dict[str, Any]:
        """Kembalikan representasi dictionary untuk penyimpanan/UI."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeProposal":
        """Buat KnowledgeProposal dari dictionary."""
        return cls(
            proposal_id=data.get("proposal_id", str(uuid.uuid4())[:8]),
            title=data.get("title", ""),
            description=data.get("description", ""),
            category=data.get("category", ""),
            symptoms=data.get("symptoms", []),
            suggested_checks=data.get("suggested_checks", []),
            suggested_solutions=data.get("suggested_solutions", []),
            citations=data.get("citations", []),
            source_type=data.get("source_type", "local_guidance"),
            status=data.get("status", "pending"),
            created_at=data.get("created_at", datetime.now().isoformat()),
            updated_at=data.get("updated_at", datetime.now().isoformat()),
            review_note=data.get("review_note", ""),
        )

    def update_status(self, status: str, review_note: str = "") -> None:
        """Perbarui status proposal."""
        if status not in PROPOSAL_STATUS_VALUES:
            raise ValueError(f"Status tidak valid: {status}")
        self.status = status
        self.updated_at = datetime.now().isoformat()
        if review_note:
            self.review_note = review_note


class KnowledgeProposalQueue:
    """Antrian usulan pengetahuan dengan penyimpanan lokal."""

    def __init__(self, storage_path: str | Path | None = None):
        if storage_path is None:
            project_root = Path(__file__).resolve().parent.parent
            storage_path = project_root / "data" / "knowledge_proposals.json"
        self.storage_path = Path(storage_path)
        self._proposals: dict[str, KnowledgeProposal] = {}
        # None = storage sehat; string = pesan error yang memblokir mutasi.
        self.storage_error: str | None = None
        self._load()

    @property
    def is_writable(self) -> bool:
        """True jika storage sehat dan operasi mutasi diizinkan."""
        return self.storage_error is None

    def _ensure_writable(self) -> None:
        """Tolak mutasi ketika storage rusak/gagal dimuat."""
        if self.storage_error is not None:
            raise ProposalStorageError(self.storage_error)

    def _load(self) -> None:
        """Muat proposal dari file JSON tanpa merusak data saat gagal.

        Jika file rusak atau gagal dibaca, keadaan storage ditandai error dan
        file asli dibiarkan utuh. Mutasi berikutnya akan ditolak sehingga file
        pengguna tidak tertimpa oleh dictionary kosong.
        """
        self.storage_error = None
        self._proposals = {}
        if not self.storage_path.exists():
            return
        try:
            with self.storage_path.open(encoding="utf-8") as f:
                raw = f.read()
        except OSError as exc:
            self.storage_error = f"File proposal tidak dapat dibaca: {exc}"
            return
        # File kosong dianggap belum ada proposal (bukan korupsi, tidak ada data).
        if not raw.strip():
            return
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            self.storage_error = f"File proposal rusak (JSON tidak valid): {exc}"
            return
        if not isinstance(data, dict):
            self.storage_error = "Struktur file proposal tidak valid (bukan objek JSON)."
            return
        try:
            self._proposals = {
                pid: KnowledgeProposal.from_dict(pdata)
                for pid, pdata in data.items()
            }
        except (TypeError, ValueError, AttributeError) as exc:
            self._proposals = {}
            self.storage_error = f"Data proposal tidak valid: {exc}"

    def _save(self) -> None:
        """Simpan proposal ke file JSON secara atomik."""
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.storage_path.with_suffix(".tmp")
        try:
            with temp_path.open("w", encoding="utf-8") as f:
                json.dump(
                    {pid: p.as_dict() for pid, p in self._proposals.items()},
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            temp_path.replace(self.storage_path)
        except OSError:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise

    def add(self, proposal: KnowledgeProposal) -> str:
        """Tambah proposal baru ke antrian.

        Rollback in-memory jika penulisan gagal agar state selaras dengan disk.
        """
        self._ensure_writable()
        if proposal.proposal_id in self._proposals:
            raise ValueError(f"Proposal dengan ID {proposal.proposal_id} sudah ada")
        self._proposals[proposal.proposal_id] = proposal
        try:
            self._save()
        except OSError:
            self._proposals.pop(proposal.proposal_id, None)
            raise
        return proposal.proposal_id

    def get(self, proposal_id: str) -> KnowledgeProposal | None:
        """Ambil proposal berdasarkan ID."""
        return self._proposals.get(proposal_id)

    def get_all(self) -> list[KnowledgeProposal]:
        """Ambil semua proposal, terurut dari yang terbaru."""
        return sorted(
            self._proposals.values(),
            key=lambda p: p.created_at,
            reverse=True,
        )

    def get_by_status(self, status: str) -> list[KnowledgeProposal]:
        """Ambil proposal berdasarkan status."""
        return [p for p in self._proposals.values() if p.status == status]

    def update(self, proposal_id: str, **kwargs) -> KnowledgeProposal | None:
        """Perbarui proposal dengan rollback jika penulisan gagal."""
        self._ensure_writable()
        proposal = self._proposals.get(proposal_id)
        if not proposal:
            return None
        snapshot = proposal.as_dict()
        for key, value in kwargs.items():
            if hasattr(proposal, key) and key != "proposal_id":
                setattr(proposal, key, value)
        proposal.updated_at = datetime.now().isoformat()
        try:
            self._save()
        except OSError:
            self._proposals[proposal_id] = KnowledgeProposal.from_dict(snapshot)
            raise
        return proposal

    def update_status(self, proposal_id: str, status: str, review_note: str = "") -> KnowledgeProposal | None:
        """Perbarui status proposal dengan rollback jika penulisan gagal."""
        self._ensure_writable()
        proposal = self._proposals.get(proposal_id)
        if not proposal:
            return None
        snapshot = proposal.as_dict()
        proposal.update_status(status, review_note)
        try:
            self._save()
        except OSError:
            self._proposals[proposal_id] = KnowledgeProposal.from_dict(snapshot)
            raise
        return proposal

    def delete(self, proposal_id: str) -> bool:
        """Hapus proposal dengan rollback jika penulisan gagal."""
        self._ensure_writable()
        if proposal_id not in self._proposals:
            return False
        removed = self._proposals.pop(proposal_id)
        try:
            self._save()
        except OSError:
            self._proposals[proposal_id] = removed
            raise
        return True

    def get_stats(self) -> dict[str, int]:
        """Statistik proposal per status."""
        stats = {status: 0 for status in PROPOSAL_STATUS_VALUES}
        for p in self._proposals.values():
            stats[p.status] += 1
        stats["total"] = len(self._proposals)
        return stats


def create_proposal_from_guidance(
    guidance_result: Any,
    guidance_result_obj: Any = None,
    include_citations: bool = True,
) -> KnowledgeProposal:
    """Buat KnowledgeProposal dari GuidanceResult.

    Args:
        guidance_result: Objek GuidanceResult atau dict dengan structure serupa.
        guidance_result_obj: Objek GuidanceResult asli (opsional) untuk akses ke citations asli.
        include_citations: Apakah sertakan citations dalam proposal.

    Returns:
        KnowledgeProposal baru dengan status pending.
    """
    # Handle both GuidanceResult object and dict
    if hasattr(guidance_result, "local_assessment"):
        assessment = guidance_result.local_assessment
        knowledge_status = guidance_result.knowledge_status
        offline_guidance = guidance_result.offline_guidance
        citations = guidance_result.citations if include_citations else []
    else:
        assessment = guidance_result.get("local_assessment", {})
        knowledge_status = guidance_result.get("knowledge_status", "unknown")
        offline_guidance = guidance_result.get("offline_guidance")
        citations = guidance_result.get("citations", []) if include_citations else []

    # Build description from assessment
    description_parts = []
    if hasattr(assessment, "original_text"):
        description_parts.append(f"Deskripsi pengguna: {assessment.original_text}")
    elif isinstance(assessment, dict):
        description_parts.append(f"Deskripsi pengguna: {assessment.get('original_text', '')}")

    if hasattr(assessment, "explanation"):
        description_parts.append(f"Assessment: {assessment.explanation}")
    elif isinstance(assessment, dict):
        description_parts.append(f"Assessment: {assessment.get('explanation', '')}")

    description = "\n\n".join(filter(None, description_parts))

    # Extract category
    category = ""
    if hasattr(assessment, "related_categories"):
        category = ", ".join(assessment.related_categories)
    elif isinstance(assessment, dict):
        category = ", ".join(assessment.get("related_categories", []))

    # Extract symptoms
    symptoms = []
    if hasattr(assessment, "matched_symptom_ids"):
        symptoms = list(assessment.matched_symptom_ids)
    elif isinstance(assessment, dict):
        symptoms = list(assessment.get("matched_symptom_ids", []))

    # Extract checks and solutions from offline guidance
    suggested_checks = []
    suggested_solutions = []
    if offline_guidance:
        if hasattr(offline_guidance, "checks"):
            suggested_checks = list(offline_guidance.checks)
        elif isinstance(offline_guidance, dict):
            suggested_checks = list(offline_guidance.get("checks", []))
        if hasattr(offline_guidance, "solutions"):
            suggested_solutions = list(offline_guidance.solutions)
        elif isinstance(offline_guidance, dict):
            suggested_solutions = list(offline_guidance.get("solutions", []))

    # Convert citations
    citations_data = []
    if hasattr(citations, "__iter__"):
        for c in citations:
            if hasattr(c, "as_dict"):
                citations_data.append(c.as_dict())
            elif isinstance(c, dict):
                citations_data.append(c)
            else:
                citations_data.append({
                    "title": getattr(c, "title", ""),
                    "source_name": getattr(c, "source_name", ""),
                    "source_domain": getattr(c, "source_domain", ""),
                    "url": getattr(c, "url", ""),
                    "snippet": getattr(c, "snippet", ""),
                    "confidence": getattr(c, "confidence", "low"),
                })

    return KnowledgeProposal(
        title=f"Usulan: {c.get('title', 'Usulan Baru')}" if (c := (citations_data[0] if citations_data else {})) else "Usulan: Baru",
        description=description,
        category=category,
        symptoms=symptoms,
        suggested_checks=suggested_checks,
        suggested_solutions=suggested_solutions,
        citations=citations_data,
        source_type="local_guidance" if not citations_data else "external_research",
        status="pending",
    )


# Global instance untuk kemudahan akses
_default_queue: KnowledgeProposalQueue | None = None


def get_proposal_queue() -> KnowledgeProposalQueue:
    """Dapatkan instance global KnowledgeProposalQueue."""
    global _default_queue
    if _default_queue is None:
        _default_queue = KnowledgeProposalQueue()
    return _default_queue
