"""Integrasi terkontrol dari Knowledge Proposal ke Knowledge Base (hardened).

Mekanisme:
- Write-ahead journal dengan status transaksi (pending/kb_written/committed/aborted/rollback_failed).
- Atomic write untuk KB, log, dan journal (temp + replace).
- Recovery idempoten pada startup integrasi (detect orphan KB/log, forward-complete log, block ambiguitas).
- Cross-platform file locking (fcntl / msvcrt) untuk menghindari race condition.
- Rollback dengan verifikasi SHA-256; gagal restore → status rollback_failed → blokir integrasi berikutnya.
- Preview aman terhadap log/journal rusak.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from core.exceptions import KnowledgeBaseValidationError
from core.knowledge_base import _validate_symptoms_structure

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RUNTIME_DIR = DATA_DIR / "runtime" / "knowledge_integration"

DEFAULT_SYMPTOMS_PATH = DATA_DIR / "symptoms.json"
DEFAULT_INTEGRATIONS_PATH = RUNTIME_DIR / "integrations.json"
DEFAULT_BACKUP_DIR = RUNTIME_DIR / "backups"
DEFAULT_JOURNAL_PATH = RUNTIME_DIR / "journal.json"
DEFAULT_LOCK_PATH = RUNTIME_DIR / "integration.lock"

INTEGRATED_SOURCE = "integrated_proposal"
SYMPTOM_ID_PREFIX = "sym_integrated_"

_DEFINITIVE_CLAIM_PHRASES = (
    "pasti rusak",
    "sudah pasti",
    "dipastikan rusak",
    "jelas rusak",
    "mutlak rusak",
    "confirmed rusak",
    "terbukti rusak",
)


class IntegrationLockError(Exception):
    """Gagal memperoleh lock integrasi (race condition / konflik)."""


class IntegrationLogError(Exception):
    """Log integrasi tidak dapat dibaca (rusak / unreadable)."""


class RollbackVerificationError(Exception):
    """Restoration backup tidak sesuai (SHA mismatch)."""


def _now_iso() -> str:
    return datetime.now().isoformat()


def _normalize(text: str) -> str:
    import re
    if not isinstance(text, str):
        return ""
    lowered = text.lower().strip()
    cleaned = re.sub(r"[^\w\s]", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path, *, missing_is_empty: bool) -> dict[str, Any]:
    if not path.exists():
        if missing_is_empty:
            return {}
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"File '{path}' bukan objek JSON yang valid.")
    return data


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Tulis JSON secara atomik (temp + replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp{uuid.uuid4().hex[:8]}")
    try:
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        temp_path.replace(path)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _load_journal(journal_path: Path) -> dict[str, Any]:
    """Muat journal; raise jika rusak/unreadable."""
    if not journal_path.exists():
        return {}
    try:
        data = json.loads(journal_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        raise ValueError(f"Journal rusak/tidak dapat dibaca: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Journal bukan objek JSON yang valid.")
    return data


def _save_journal(journal_path: Path, journal: dict[str, Any]) -> None:
    _atomic_write_json(journal_path, journal)


def _load_symptoms(symptoms_path: Path) -> dict[str, Any]:
    data = _load_json(symptoms_path, missing_is_empty=False)
    # validasi minimal (tidak lengkap seperti knowledge_base._validate_symptoms_structure)
    if not isinstance(data.get("symptoms"), list):
        raise KnowledgeBaseValidationError("symptoms.json: 'symptoms' bukan list")
    return data


def _symptom_map(symptoms_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {sym.get("id"): sym for sym in symptoms_data.get("symptoms", [])}


def _valid_category_ids(symptoms_data: dict[str, Any]) -> set[str]:
    return {cat.get("id") for cat in symptoms_data.get("categories", [])}


def _resolve_categories(
    proposal: Any, symptoms_data: dict[str, Any]
) -> list[str]:
    valid_ids = _valid_category_ids(symptoms_data)
    symptoms = _symptom_map(symptoms_data)

    resolved: list[str] = []
    raw_category = (getattr(proposal, "category", "") or "").strip()
    for part in raw_category.split(","):
        cat_id = part.strip()
        if cat_id in valid_ids and cat_id not in resolved:
            resolved.append(cat_id)

    for sid in getattr(proposal, "symptoms", []) or []:
        symptom = symptoms.get(sid)
        if not symptom:
            continue
        for cat_id in symptom.get("related_categories", []):
            if cat_id in valid_ids and cat_id not in resolved:
                resolved.append(cat_id)
    return resolved


def _validate_references(
    citations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    from urllib.parse import urlparse

    valid_refs: list[dict[str, Any]] = []
    issues: list[str] = []
    for citation in citations or []:
        if not isinstance(citation, dict):
            continue
        title = (citation.get("title") or "").strip()
        url = (citation.get("url") or "").strip()
        if url:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                issues.append(f"Referensi memiliki URL tidak valid: {url}")
                continue
        valid_refs.append(citation)
    return valid_refs, issues


def _contains_definitive_claim(text: str) -> bool:
    lowered = (text or "").lower()
    return any(phrase in lowered for phrase in _DEFINITIVE_CLAIM_PHRASES)


def _build_proposed_symptom(
    proposal: Any,
    categories: list[str],
    references: list[dict[str, Any]],
) -> dict[str, Any]:
    pid = getattr(proposal, "proposal_id", "")
    title = (getattr(proposal, "title", "") or "").strip()
    description = (getattr(proposal, "description", "") or "").strip()

    name = title
    if _normalize(name) in {"", "usulan baru", "usulan"}:
        first_line = description.splitlines()[0].strip() if description else ""
        if first_line.lower().startswith("deskripsi pengguna:"):
            first_line = first_line.split(":", 1)[1].strip()
        name = first_line[:120] if first_line else "Pengetahuan Terintegrasi"

    return {
        "id": f"{SYMPTOM_ID_PREFIX}{pid}",
        "name": name,
        "description": description,
        "related_categories": list(categories),
        "source": INTEGRATED_SOURCE,
        "proposal_id": pid,
        "integrated_at": _now_iso(),
        "integrated_checks": list(getattr(proposal, "suggested_checks", []) or []),
        "integrated_solutions": list(getattr(proposal, "suggested_solutions", []) or []),
        "references": list(references),
    }


def validate_proposal_for_integration(
    proposal: Any,
    symptoms_data: dict[str, Any],
    integration_log: dict[str, Any] | None = None,
) -> dict[str, Any]:
    integration_log = integration_log or {}
    issues: list[str] = []
    warnings: list[str] = []
    incomplete: list[str] = []
    duplicates: list[str] = []

    pid = getattr(proposal, "proposal_id", "")
    status = getattr(proposal, "status", "")
    title = (getattr(proposal, "title", "") or "").strip()
    description = (getattr(proposal, "description", "") or "").strip()
    checks = [c for c in (getattr(proposal, "suggested_checks", []) or []) if str(c).strip()]
    solutions = [
        s for s in (getattr(proposal, "suggested_solutions", []) or []) if str(s).strip()
    ]
    citations = list(getattr(proposal, "citations", []) or [])

    already_integrated = pid in integration_log
    if already_integrated:
        rec = integration_log.get(pid) or {}
        issues.append(
            "Proposal sudah diintegrasikan"
            + (f" pada {rec.get('integrated_at')}" if rec.get("integrated_at") else "")
            + f" sebagai symptom '{rec.get('symptom_id', '-')}'."
        )

    if status != "approved":
        issues.append(f"Status proposal '{status}' bukan 'approved'.")

    if not title:
        issues.append("Judul proposal kosong.")
        incomplete.append("judul")
    if not description:
        issues.append("Deskripsi proposal kosong.")
        incomplete.append("deskripsi")

    categories = _resolve_categories(proposal, symptoms_data)
    if not categories:
        issues.append(
            "Kategori tidak dapat dipetakan ke kategori Knowledge Base yang valid "
            "(driver_software, overheating, storage_disk, ram_memory)."
        )
        incomplete.append("kategori")

    symptoms = _symptom_map(symptoms_data)
    referenced_symptoms: list[dict[str, Any]] = []
    for sid in getattr(proposal, "symptoms", []) or []:
        symptom = symptoms.get(sid)
        referenced_symptoms.append(
            {"id": sid, "name": symptom.get("name") if symptom else None, "valid": bool(symptom)}
        )
        if not symptom:
            issues.append(f"Gejala '{sid}' tidak ditemukan pada Knowledge Base.")

    if not checks:
        issues.append("Langkah pemeriksaan belum diisi.")
        incomplete.append("langkah_pemeriksaan")
    if not solutions:
        issues.append("Solusi belum diisi.")
        incomplete.append("solusi")

    if _contains_definitive_claim(title) or _contains_definitive_claim(description):
        issues.append(
            "Kandungan memuat klaim diagnosis pasti tanpa bukti ('pasti rusak' dan sejenisnya)."
        )

    valid_references, ref_issues = _validate_references(citations)
    issues.extend(ref_issues)
    if not valid_references:
        warnings.append("Tidak ada referensi sumber; pengetahuan berbasis panduan lokal.")

    if _normalize(title) in {"", "usulan baru", "usulan"}:
        warnings.append(
            "Judul generik 'Usulan: Baru'; preview memakai kalimat pertama deskripsi sebagai nama gejala."
        )

    # Deteksi duplikasi terhadap KB existing
    proposed_id = f"{SYMPTOM_ID_PREFIX}{pid}"
    existing_names = {_normalize(sym.get("name", "")): sym.get("id") for sym in _symptom_map(load_symptoms(DEFAULT_SYMPTOMS_PATH)).values()}
    # gunakan symptoms_data bukan DEFAULT karena preview read-only
    existing_names = {_normalize(sym.get("name", "")): sym.get("id") for sym in _symptom_map(symptoms_data).values()}
    existing_desc = {_normalize(sym.get("description", "")): sym.get("id") for sym in _symptom_map(symptoms_data).values()}

    if proposed_id in _symptom_map(symptoms_data):
        duplicates.append(f"Symptom '{proposed_id}' sudah ada di Knowledge Base.")
    norm_name = _normalize(title)
    if norm_name and norm_name in existing_names and existing_names[norm_name] != proposed_id:
        duplicates.append(
            f"Judul serupa sudah ada sebagai symptom '{existing_names[norm_name]}'."
        )
    norm_desc = _normalize(description)
    if norm_desc and norm_desc in existing_desc and existing_desc[norm_desc] != proposed_id:
        duplicates.append(
            f"Deskripsi identik sudah ada sebagai symptom '{existing_desc[norm_desc]}'."
        )

    proposed_symptom = None
    if categories and title and description:
        proposed_symptom = _build_proposed_symptom(proposal, categories, valid_references)

    valid = not issues and not duplicates and not already_integrated

    return {
        "valid": valid,
        "already_integrated": already_integrated,
        "issues": issues,
        "warnings": warnings,
        "duplicates": duplicates,
        "incomplete": incomplete,
        "categories": categories,
        "referenced_symptoms": _symptom_map(symptoms_data),  # oversize? no, small
        "references": valid_references,
        "proposed_symptom": proposed_symptom,
    }


def build_integration_preview(
    proposal: Any,
    symptoms_path: str | Path | None = None,
    integrations_path: str | Path | None = None,
) -> dict[str, Any]:
    """Bangun pratinjau integrasi (read-only). Aman terhadap log/journal rusak."""
    try:
        symptoms_data = load_symptoms_data(symptoms_path)
    except (FileNotFoundError, json.JSONDecodeError, KnowledgeBaseValidationError, ValueError) as exc:
        return {
            "valid": False,
            "already_integrated": False,
            "issues": [f"Knowledge Base tidak dapat dibaca: {exc}"],
            "warnings": [],
            "duplicates": [],
            "incomplete": [],
            "categories": [],
            "referenced_symptoms": [],
            "references": [],
            "proposed_symptom": None,
            "title": getattr(proposal, "title", ""),
            "description": getattr(proposal, "description", ""),
            "raw_category": getattr(proposal, "category", ""),
            "checks": list(getattr(proposal, "suggested_checks", []) or []),
            "solutions": list(getattr(proposal, "suggested_solutions", []) or []),
        }

    try:
        log = load_integration_log(integrations_path)
    except IntegrationLogError as exc:
        return {
            "valid": False,
            "already_integrated": False,
            "issues": [f"Log integrasi tidak dapat dibaca: {exc}"],
            "warnings": [],
            "duplicates": [],
            "incomplete": [],
            "categories": [],
            "referenced_symptoms": [],
            "references": [],
            "proposed_symptom": None,
            "title": getattr(proposal, "title", ""),
            "description": getattr(proposal, "description", ""),
            "raw_category": getattr(proposal, "category", ""),
            "checks": list(getattr(proposal, "suggested_checks", []) or []),
            "solutions": list(getattr(proposal, "suggested_solutions", []) or []),
        }

    preview = validate_proposal_for_integration(proposal, symptoms_data, log)
    preview.update(
        {
            "title": getattr(proposal, "title", ""),
            "description": getattr(proposal, "description", ""),
            "raw_category": getattr(proposal, "category", ""),
            "checks": list(getattr(proposal, "suggested_checks", []) or []),
            "solutions": list(getattr(proposal, "suggested_solutions", []) or []),
        }
    )
    return preview


def load_integration_log(
    integrations_path: str | Path | None = None,
) -> dict[str, Any]:
    """Muat log integrasi; raise IntegrationLogError jika rusak/tidak terbaca."""
    path = (
        Path(integrations_path)
        if integrations_path is not None
        else DEFAULT_INTEGRATIONS_PATH
    )
    try:
        return _load_json(path, missing_is_empty=True)
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        raise IntegrationLogError(f"Log integrasi tidak dapat dibaca: {exc}") from exc


def get_integration_status(
    proposal_id: str,
    integrations_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Ambil record integrasi; raise IntegrationLogError jika log rusak."""
    log = load_integration_log(integrations_path)
    record = log.get(proposal_id)
    return record if isinstance(record, dict) else None


# ==================== Transaction Journal & Recovery ====================

def _unresolved_transactions(journal: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Kembalikan list (tx_id, record) untuk status belum selesai."""
    unresolved_statuses = {"pending", "kb_written", "rollback_failed"}
    return [
        (tid, rec) for tid, rec in journal.items()
        if rec.get("status") in unresolved_statuses
    ]


def recover_pending_transaction(
    symptoms_path: str | Path | None = None,
    integrations_path: str | Path | None = None,
    backup_dir: str | Path | None = None,
    journal_path: str | Path | None = None,
) -> dict[str, Any]:
    """Pemulihan transaksi yang tertinggal; idempoten, aman, block bila ambigu.

    Returns:
        {
            "blocked": bool,
            "action": "none" | "recovered" | "blocked",
            "reason": str,
            "message": str,
            "actions": list[tuple[str, str]],  # e.g. [("commit", tx_id), ("abort", tx_id)]
            "blocked_details": dict | None,
        }
    """
    symptoms_path = Path(symptoms_path) if symptoms_path else DEFAULT_SYMPTOMS_PATH
    integrations_path = Path(integrations_path) if integrations_path else DEFAULT_INTEGRATIONS_PATH
    backup_dir = Path(backup_dir) if backup_dir else DEFAULT_BACKUP_DIR
    journal_path = Path(journal_path) if journal_path else DEFAULT_JOURNAL_PATH

    # 1. Muat journal; corrupt → block
    try:
        journal = _load_journal(journal_path)
    except (ValueError, OSError) as exc:
        return {
            "blocked": True,
            "action": "blocked",
            "reason": "journal_unreadable",
            "message": f"Journal integrasi rusak/tidak dapat dibaca: {journal_path}. Perbaiki atau hapus journal sebelum melanjutkan.",
            "actions": [],
            "blocked_details": {"journal_path": str(journal_path), "error": str(exc)},
        }

    unresolved = _unresolved_transactions(journal)
    if not unresolved:
        return {"blocked": False, "action": "none", "reason": "no_unresolved", "message": "", "actions": []}

    # 2. rollback_failed → block (jangan auto-retry)
    for tid, rec in unresolved:
        if rec.get("status") == "rollback_failed":
            return {
                "blocked": True,
                "action": "blocked",
                "reason": "rollback_failed",
                "message": (
                    f"Transaksi {tid} gagal rollback. Backup: {rec.get('backup_path')}. "
                    "Integrasi diblokir hingga pemulihan manual. Jangan hapus backup."
                ),
                "actions": [],
                "blocked_details": {"transaction_id": tid, "backup_path": rec.get("backup_path")},
            }

    # 3. Muat KB & log (fresh, guarded)
    try:
        symptoms_data = _load_symptoms(symptoms_path)
    except (FileNotFoundError, json.JSONDecodeError, KnowledgeBaseValidationError, ValueError) as exc:
        return {
            "blocked": True,
            "action": "blocked",
            "reason": "kb_unreadable",
            "message": f"Knowledge Base tidak dapat dibaca: {exc}",
            "actions": [],
            "blocked_details": {"error": str(exc)},
        }

    try:
        log = load_integration_log(integrations_path)
    except IntegrationLogError:
        return {
            "blocked": True,
            "action": "blocked",
            "reason": "log_unreadable",
            "message": "Log integrasi tidak dapat dibaca. Integrasi diblokir hingga log diperbaiki.",
            "actions": [],
            "blocked_details": {"integrations_path": str(integrations_path)},
        }

    symptoms = _symptom_map(_load_symptoms(symptoms_path).get("symptoms", []))
    # Reload fresh for accuracy
    kb_data = _load_symptoms(symptoms_path)
    symptoms = _symptom_map(kb_data)

    actions_taken = []
    for tid, rec in sorted(unresolved, key=lambda x: x[1].get("started_at", "")):
        status = rec.get("status", "pending")
        pid = rec.get("proposal_id")
        sid = rec.get("symptom_id")
        if not pid or not sid:
            continue

        kb_has = sid in symptoms
        log_has = pid in load_integration_log(integrations_path) and load_integration_log(integrations_path)[pid].get("symptom_id") == sid

        if kb_has:
            # verify symptom's proposal_id matches
            sym = _symptom_map({"symptoms": _load_symptoms(DEFAULT_SYMPTOMS_PATH).get("symptoms", [])}).get(sid)
            if not sym or sym.get("proposal_id") != pid:
                return {
                    "blocked": True,
                    "action": "blocked",
                    "reason": "foreign_symptom",
                    "message": f"Symptom {sid} sudah ada di KB tetapi proposal_id tidak cocok ({sym.get('proposal_id') if sym else 'none'} vs {pid}). Integrasi diblokir.",
                    "actions": [],
                    "blocked_details": {"symptom_id": sid, "proposal_id": pid},
                }

        if kb_has and (pid in load_integration_log(integrations_path) and load_integration_log(integrations_path)[pid].get("symptom_id") == sid):
            # sudah committed → finalize
            rec = dict(_load_journal(journal_path))
            rec.update(status="committed", recovered=True, updated_at=_now_iso())
            _save_journal(journal_path, rec)
            return {"blocked": False, "action": "recovered", "actions": [("commit", tid)]}
        elif not kb_has and not log_has:
            # KB & log tidak punya → aborted
            rec = dict(_load_journal(journal_path))
            rec.update(status="aborted", recovered=True, updated_at=_now_iso())
            _save_journal(journal_path, rec)
            return {"blocked": False, "action": "recovered", "actions": [("abort", tid)]}
        elif kb_has and not (pid in load_integration_log(integrations_path) and load_integration_log(integrations_path)[pid].get("symptom_id") == sid):
            # KB punya symptom, log belum final → forward-complete log
            try:
                new_log = dict(load_integration_log(integrations_path))
                new_log[pid] = {
                    "proposal_id": pid,
                    "symptom_id": sid,
                    "categories": rec.get("categories"),
                    "integrated_at": rec.get("integrated_at"),
                    "symptoms_target": str(symptoms_path),
                    "backup_path": rec.get("backup_path"),
                    "references": rec.get("references"),
                }
                _atomic_write_json(integrations_path, new_log)
                # update journal
                rec_journal = _load_journal(journal_path)
                rec_journal[tid].update(status="committed", log_written=True, log_finalized=True, updated_at=_now_iso())
                _save_journal(journal_path, rec_journal)
                return {"blocked": False, "action": "recovered", "actions": [("forward_log", tid)]}
            except OSError as exc:
                return {
                    "blocked": True,
                    "action": "blocked",
                    "reason": "log_finalize_failed",
                    "message": f"Gagal memfinalisasi log: {exc}. Integrasi diblokir.",
                    "actions": [],
                    "blocked_details": {"transaction_id": tid, "error": str(exc)},
                }
        else:  # not kb_has but log_has -> log claims integrated but KB missing
            return {
                "blocked": True,
                "action": "blocked",
                "reason": "log_without_kb",
                "message": f"Log menyarankan {pid} terintegrasi (symptom {sid}) tetapi KB tidak memiliki symptom tersebut. Integrasi diblokir.",
                "actions": [],
                "blocked_details": {"symptom_id": sid, "proposal_id": pid},
            }

    return {"blocked": False, "action": "recovered", "actions": []}


# ==================== Cross-Platform File Locking ====================

@contextmanager
def _integration_lock(lock_path: Path):
    """Context manager lock lintas-platform (fcntl / msvcrt)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    # open in append-binary to ensure file exists & lockable
    lock_file = open(lock_path, "a+b")
    try:
        _acquire_os_lock(lock_file)
        yield
    finally:
        _release_os_lock(lock_file)
        lock_file.close()


def _acquire_os_lock(lock_file):
    if os.name == "nt":
        import msvcrt
        lock_file.seek(0)
        if os.fstat(lock_file.fileno()).st_size < 1:
            lock_file.write(b"\0")
            lock_file.flush()
            lock_file.seek(0)
        try:
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise IntegrationLockError("Gagal memperoleh lock integrasi (proses lain sedang berjalan).") from exc
    else:
        import fcntl
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise IntegrationLockError("Gagal memperoleh lock integrasi (proses lain sedang berjalan).") from exc


def _release_os_lock(lock_file):
    try:
        if os.name == "nt":
            import msvcrt
            lock_file.seek(0)
            try:
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        else:
            import fcntl
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
    except OSError:
        pass


# ==================== Backup & Rollback ====================

def _unique_backup_path(src: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    candidate = backup_dir / f"{src.stem}.{stamp}{src.suffix}"
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{src.stem}.{stamp}_{counter}{src.suffix}"
        counter += 1
    return candidate


def _backup_file(src: Path, backup_dir: Path) -> Path:
    backup_path = _unique_backup_path(src, backup_dir)
    if backup_path.exists():
        raise FileExistsError(backup_path)
    shutil.copy2(src, backup_path)
    return backup_path


def _restore_from_backup(backup_path: Path, dest: Path) -> None:
    """Pulihkan file tujuan dari backup secara atomik."""
    temp_path = dest.with_name(dest.name + f".restore{uuid.uuid4().hex[:8]}")
    try:
        shutil.copy2(backup_path, temp_path)
        temp_path.replace(dest)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _verify_restore(backup_path: Path, dest: Path) -> None:
    if _sha256_file(backup_path) != _sha256_file(dest):
        raise RollbackVerificationError(
            f"Verifikasi restore gagal: SHA {_sha256_file(dest)} != backup {_sha256_file(backup_path)}"
        )


# ==================== Main Integrate ====================

def _load_symptoms(symptoms_path: Path) -> dict[str, Any]:
    return load_symptoms_data(symptoms_path)


def _sha_file(path: Path) -> str:
    return _sha256_file(path)


def integrate_proposal(
    proposal: Any,
    symptoms_path: str | Path | None = None,
    integrations_path: str | Path | None = None,
    backup_dir: str | Path | None = None,
    journal_path: str | Path | None = None,
    lock_path: str | Path | None = None,
) -> dict[str, Any]:
    """Integrasikan proposal ke KB (dengan lock, journal, recovery, rollback verified)."""
    symptoms_path = Path(symptoms_path) if symptoms_path else DEFAULT_SYMPTOMS_PATH
    integrations_path = Path(integrations_path) if integrations_path else DEFAULT_INTEGRATIONS_PATH
    backup_dir = Path(backup_dir) if backup_dir else DEFAULT_BACKUP_DIR
    journal_path = Path(journal_path) if journal_path else DEFAULT_JOURNAL_PATH
    lock_path = Path(lock_path) if lock_path else DEFAULT_LOCK_PATH

    try:
        with _integration_lock(lock_path):
            return _integrate_locked(
                proposal, symptoms_path, integrations_path, backup_dir,
                journal_path, lock_path
            )
    except IntegrationLockError as exc:
        return {"success": False, "stage": "lock", "message": str(exc)}


def _integrate_locked(
    proposal: Any,
    symptoms_path: Path,
    integrations_path: Path,
    backup_dir: Path,
    journal_path: Path,
    lock_path: Path,
) -> dict[str, Any]:
    # 1. Recovery (di dalam lock)
    recovery = recover_pending_transaction(
        symptoms_path=symptoms_path,
        integrations_path=integrations_path,
        backup_dir=backup_dir,
        journal_path=journal_path,
    )
    if recovery.get("blocked"):
        return {
            "success": False,
            "stage": "blocked",
            "message": recovery.get("message", "Integrasi diblokir oleh recovery."),
            "recovery": recovery,
        }

    # 2. Load KB & log (fresh)
    try:
        symptoms_data = load_symptoms_data(symptoms_path)
    except (FileNotFoundError, json.JSONDecodeError, KnowledgeBaseValidationError, ValueError) as exc:
        return {"success": False, "stage": "load", "message": f"Knowledge Base tidak dapat dibaca: {exc}"}
    try:
        log = load_integration_log(integrations_path)
    except IntegrationLogError as exc:
        return {"success": False, "stage": "load_log", "message": f"Log integrasi tidak dapat dibaca: {exc}"}

    # 3. Validasi
    preview = validate_proposal_for_integration(proposal, symptoms_data, log)
    if not preview["valid"]:
        return {
            "success": False,
            "stage": "validation",
            "message": "Proposal belum memenuhi persyaratan integrasi.",
            "preview": preview,
        }

    pid = getattr(proposal, "proposal_id", "")
    proposed_symptom = preview["proposed_symptom"]
    if not proposed_symptom:
        return {"success": False, "stage": "validation", "message": "Proposed symptom tidak dapat dibangun."}

    # 4. Backup
    try:
        backup_path = _backup_file(symptoms_path, backup_dir)
    except OSError as exc:
        return {"success": False, "stage": "backup", "message": f"Gagal membuat backup Knowledge Base: {exc}"}

    # 5. Journal transaction start
    tx_id = str(uuid.uuid4())[:12]
    kb_before_sha = _sha_file(symptoms_path)
    tx_record = {
        "transaction_id": tx_id,
        "proposal_id": pid,
        "symptom_id": proposed_symptom["id"],
        "status": "pending",
        "phase": "backup_done",
        "symptoms_path": str(symptoms_path),
        "integrations_path": str(integrations_path),
        "backup_path": str(backup_path),
        "kb_sha_before": kb_before_sha,
        "categories": preview["categories"],
        "references": preview["references"],
        "integrated_at": proposed_symptom["integrated_at"],
        "started_at": _now_iso(),
        "updated_at": _now_iso(),
        "kb_written": False,
        "log_written": False,
    }
    journal = _load_journal(journal_path)
    journal[tx_id] = tx_record
    try:
        _save_journal(journal_path, journal)
    except OSError as exc:
        return {"success": False, "stage": "journal", "message": f"Gagal menulis journal transaksi: {exc}"}

    # --- Helpers for failure handling ---
    def _fail_with_rollback(stage: str, cause: Exception, tx_id_local: str, backup_path_local: Path, symptoms_path_local: Path, journal_local: dict, kb_before_sha_local: str) -> dict[str, Any]:
        try:
            _restore_from_backup(Path(backup_path_local), symptoms_path_local)
            _verify_restore(Path(backup_path_local), symptoms_path_local)
            # KB restored & verified
            journal_local[tx_id_local].update(status="aborted", error=str(cause), updated_at=_now_iso())
            _save_journal(journal_path, journal_local)
            return {
                "success": False,
                "stage": stage,
                "rollback_ok": True,
                "affected_file": str(symptoms_path_local),
                "backup_path": str(backup_path_local),
                "message": f"Integrasi gagal ({stage}) dan Knowledge Base dipulihkan terverifikasi: {cause}",
            }
        except (OSError, RollbackVerificationError) as restore_exc:
            # rollback failed
            journal_local[tx_id_local].update(status="rollback_failed", error=f"{cause}; restore: {restore_exc}", updated_at=_now_iso())
            try:
                _save_journal(journal_path, journal_local)
            except OSError:
                pass
            return {
                "success": False,
                "stage": "rollback_failed",
                "rollback_ok": False,
                "affected_file": str(symptoms_path_local),
                "backup_path": str(backup_path_local),
                "message": f"Integrasi gagal ({stage}); rollback GAGAL: {restore_exc}. Backup: {backup_path_local}. Integrasi berikutnya diblokir hingga pemulihan manual.",
            }

    # 6. Write KB
    merged = copy.deepcopy(_load_symptoms(symptoms_path))
    merged.setdefault("symptoms", []).append(proposed_symptom)
    try:
        _atomic_write_json(symptoms_path, merged)
    except OSError as exc:
        return _fail_with_rollback("write_kb", exc, tx_id, backup_path, symptoms_path, journal, kb_before_sha)

    # 7. Re-validate KB
    try:
        reloaded = _load_symptoms(symptoms_path)
        if not any(sym.get("id") == proposed_symptom["id"] for sym in reloaded.get("symptoms", [])):
            raise KnowledgeBaseValidationError("Symptom hasil integrasi tidak ditemukan setelah penulisan.")
    except Exception as exc:
        return _fail_with_rollback("write_validate", exc, tx_id, backup_path, symptoms_path, journal, kb_before_sha)

    # 8. Update journal: KB written
    journal = _load_journal(journal_path)
    journal[tx_id].update(
        status="kb_written",
        kb_written=True,
        kb_sha_after=_sha_file(symptoms_path),
        updated_at=_now_iso(),
    )
    _save_journal(journal_path, journal)

    # 9. Write integration log
    log_record = {
        "proposal_id": pid,
        "symptom_id": proposed_symptom["id"],
        "categories": preview["categories"],
        "integrated_at": proposed_symptom["integrated_at"],
        "symptoms_target": str(symptoms_path),
        "backup_path": str(backup_path),
        "references": preview["references"],
    }
    new_log = dict(load_integration_log(integrations_path))
    new_log[pid] = log_record
    try:
        _atomic_write_json(integrations_path, new_log)
    except OSError as exc:
        # rollback KB
        return _fail_with_rollback("log", exc, tx_id, backup_path, symptoms_path, journal, kb_before_sha)

    # 9b. Update journal: log written
    journal = _load_journal(journal_path)
    journal[tx_id].update(status="committed", log_written=True, updated_at=_now_iso())
    _save_journal(journal_path, journal)

    # 9c. Finalize (success)
    return {
        "success": True,
        "stage": "integrated",
        "message": "Pengetahuan berhasil diintegrasikan ke Knowledge Base.",
        "symptom_id": proposed_symptom["id"],
        "categories": preview["categories"],
        "backup_path": str(backup_path),
        "integrated_at": proposed_symptom["integrated_at"],
        "record": new_log[pid],
        "transaction_id": tx_id,
    }


# ==================== Load Helpers ====================

def load_symptoms_data(symptoms_path: str | Path | None = None) -> dict[str, Any]:
    """Muat dan validasi struktur symptoms.json."""
    path = Path(symptoms_path) if symptoms_path is not None else DEFAULT_SYMPTOMS_PATH
    data = _load_json(path, missing_is_empty=False)
    # minimal validation (mirrors knowledge_base._validate_symptoms_structure minimally)
    if not isinstance(data.get("symptoms"), list):
        raise KnowledgeBaseValidationError("symptoms.json: 'symptoms' bukan list")
    if not isinstance(data.get("categories"), list) or not data["categories"]:
        raise KnowledgeBaseValidationError("symptoms.json: 'categories' harus list non-kosong")
    return data


def _symptom_map(symptoms_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {sym.get("id"): sym for sym in symptoms_data.get("symptoms", [])}


def _valid_category_ids(symptoms_data: dict[str, Any]) -> set[str]:
    return {cat.get("id") for cat in symptoms_data.get("categories", [])}


def _resolve_categories(
    proposal: Any, symptoms_data: dict[str, Any]
) -> list[str]:
    valid_ids = _valid_category_ids(symptoms_data)
    symptoms = _symptom_map(symptoms_data)

    resolved: list[str] = []
    raw_category = (getattr(proposal, "category", "") or "").strip()
    for part in raw_category.split(","):
        cat_id = part.strip()
        if cat_id in valid_ids and cat_id not in resolved:
            resolved.append(cat_id)

    for sid in getattr(proposal, "symptoms", []) or []:
        symptom = symptoms.get(sid)
        if not symptom:
            continue
        for cat_id in symptom.get("related_categories", []):
            if cat_id in valid_ids and cat_id not in resolved:
                resolved.append(cat_id)
    return resolved


def _validate_references(
    citations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    from urllib.parse import urlparse

    valid_refs: list[dict[str, Any]] = []
    issues: list[str] = []
    for citation in citations or []:
        if not isinstance(citation, dict):
            continue
        title = (citation.get("title") or "").strip()
        url = (citation.get("url") or "").strip()
        if url:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                issues.append(f"Referensi memiliki URL tidak valid: {url}")
                continue
        valid_refs.append(citation)
    return valid_refs, issues


def _contains_definitive_claim(text: str) -> bool:
    lowered = (text or "").lower()
    return any(phrase in lowered for phrase in _DEFINITIVE_CLAIM_PHRASES)


def _build_proposed_symptom(
    proposal: Any,
    categories: list[str],
    references: list[dict[str, Any]],
) -> dict[str, Any]:
    pid = getattr(proposal, "proposal_id", "")
    title = (getattr(proposal, "title", "") or "").strip()
    description = (getattr(proposal, "description", "") or "").strip()

    name = title
    if _normalize(name) in {"", "usulan baru", "usulan"}:
        first_line = description.splitlines()[0].strip() if description else ""
        if first_line.lower().startswith("deskripsi pengguna:"):
            first_line = first_line.split(":", 1)[1].strip()
        name = first_line[:120] if first_line else "Pengetahuan Terintegrasi"

    return {
        "id": f"{SYMPTOM_ID_PREFIX}{pid}",
        "name": name,
        "description": description,
        "related_categories": list(categories),
        "source": INTEGRATED_SOURCE,
        "proposal_id": pid,
        "integrated_at": _now_iso(),
        "integrated_checks": list(getattr(proposal, "suggested_checks", []) or []),
        "integrated_solutions": list(getattr(proposal, "suggested_solutions", []) or []),
        "references": list(references),
    }


def validate_proposal_for_integration(
    proposal: Any,
    symptoms_data: dict[str, Any],
    integration_log: dict[str, Any] | None = None,
) -> dict[str, Any]:
    integration_log = integration_log or {}
    issues: list[str] = []
    warnings: list[str] = []
    incomplete: list[str] = []
    duplicates: list[str] = []

    pid = getattr(proposal, "proposal_id", "")
    status = getattr(proposal, "status", "")
    title = (getattr(proposal, "title", "") or "").strip()
    description = (getattr(proposal, "description", "") or "").strip()
    checks = [c for c in (getattr(proposal, "suggested_checks", []) or []) if str(c).strip()]
    solutions = [
        s for s in (getattr(proposal, "suggested_solutions", []) or []) if str(s).strip()
    ]
    citations = list(getattr(proposal, "citations", []) or [])

    already_integrated = pid in integration_log
    if already_integrated:
        rec = integration_log.get(pid) or {}
        issues.append(
            "Proposal sudah diintegrasikan"
            + (f" pada {rec.get('integrated_at')}" if rec.get("integrated_at") else "")
            + f" sebagai symptom '{rec.get('symptom_id', '-')}'."
        )

    if status != "approved":
        issues.append(f"Status proposal '{status}' bukan 'approved'.")

    if not title:
        issues.append("Judul proposal kosong.")
        incomplete.append("judul")
    if not description:
        issues.append("Deskripsi proposal kosong.")
        incomplete.append("deskripsi")

    categories = _resolve_categories(proposal, symptoms_data)
    if not categories:
        issues.append(
            "Kategori tidak dapat dipetakan ke kategori Knowledge Base yang valid "
            "(driver_software, overheating, storage_disk, ram_memory)."
        )
        incomplete.append("kategori")

    symptoms = _symptom_map(symptoms_data)
    referenced_symptoms: list[dict[str, Any]] = []
    for sid in getattr(proposal, "symptoms", []) or []:
        symptom = symptoms.get(sid)
        referenced_symptoms.append(
            {"id": sid, "name": symptom.get("name") if symptom else None, "valid": bool(symptom)}
        )
        if not symptom:
            issues.append(f"Gejala '{sid}' tidak ditemukan pada Knowledge Base.")

    if not checks:
        issues.append("Langkah pemeriksaan belum diisi.")
        incomplete.append("langkah_pemeriksaan")
    if not solutions:
        issues.append("Solusi belum diisi.")
        incomplete.append("solusi")

    if _contains_definitive_claim(title) or _contains_definitive_claim(description):
        issues.append(
            "Kandungan memuat klaim diagnosis pasti tanpa bukti ('pasti rusak' dan sejenisnya)."
        )

    valid_references, ref_issues = _validate_references(citations)
    issues.extend(ref_issues)
    if not valid_references:
        warnings.append("Tidak ada referensi sumber; pengetahuan berbasis panduan lokal.")

    if _normalize(title) in {"", "usulan baru", "usulan"}:
        warnings.append(
            "Judul generik 'Usulan: Baru'; preview memakai kalimat pertama deskripsi sebagai nama gejala."
        )

    # Deteksi duplikasi
    proposed_id = f"{SYMPTOM_ID_PREFIX}{pid}"
    existing_names = {_normalize(sym.get("name", "")): sym.get("id") for sym in _symptom_map(symptoms_data).values()}
    existing_desc = {_normalize(sym.get("description", "")): sym.get("id") for sym in _symptom_map(symptoms_data).values()}

    if proposed_id in _symptom_map(symptoms_data):
        duplicates.append(f"Symptom '{proposed_id}' sudah ada di Knowledge Base.")
    norm_name = _normalize(title)
    if norm_name and norm_name in existing_names and existing_names[norm_name] != proposed_id:
        duplicates.append(
            f"Judul serupa sudah ada sebagai symptom '{existing_names[norm_name]}'."
        )
    norm_desc = _normalize(description)
    if norm_desc and norm_desc in existing_desc and existing_desc[norm_desc] != proposed_id:
        duplicates.append(
            f"Deskripsi identik sudah ada sebagai symptom '{existing_desc[norm_desc]}'."
        )

    proposed_symptom = None
    if categories and title and description:
        proposed_symptom = _build_proposed_symptom(proposal, categories, valid_references)

    valid = not issues and not duplicates and not already_integrated

    return {
        "valid": valid,
        "already_integrated": already_integrated,
        "issues": issues,
        "warnings": warnings,
        "duplicates": duplicates,
        "incomplete": incomplete,
        "categories": categories,
        "referenced_symptoms": list(_symptom_map(symptoms_data).values()),
        "references": valid_references,
        "proposed_symptom": proposed_symptom,
    }


# ==================== UI-friendly functions ====================

def _symptom_map(symptoms_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {sym.get("id"): sym for sym in symptoms_data.get("symptoms", [])}


def _valid_category_ids(symptoms_data: dict[str, Any]) -> set[str]:
    return {cat.get("id") for cat in symptoms_data.get("categories", [])}


def _normalize(text: str) -> str:
    import re
    if not isinstance(text, str):
        return ""
    lowered = text.lower().strip()
    cleaned = re.sub(r"[^\w\s]", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path, *, missing_is_empty: bool) -> dict[str, Any]:
    if not path.exists():
        if missing_is_empty:
            return {}
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"File '{path}' bukan objek JSON yang valid.")
    return data


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp{uuid.uuid4().hex[:8]}")
    try:
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        temp_path.replace(path)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _load_journal(journal_path: Path) -> dict[str, Any]:
    if not journal_path.exists():
        return {}
    try:
        data = json.loads(journal_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        raise ValueError(f"Journal rusak/tidak dapat dibaca: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Journal bukan objek JSON yang valid.")
    return data


def _save_journal(journal_path: Path, journal: dict[str, Any]) -> None:
    _atomic_write_json(journal_path, journal)


def _unique_backup_path(src: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    candidate = backup_dir / f"{src.stem}.{stamp}{src.suffix}"
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{src.stem}.{stamp}_{counter}{src.suffix}"
        counter += 1
    return candidate


def _backup_file(src: Path, backup_dir: Path) -> Path:
    backup_path = _unique_backup_path(src, backup_dir)
    if backup_path.exists():
        raise FileExistsError(backup_path)
    shutil.copy2(src, backup_path)
    return backup_path


def _restore_from_backup(backup_path: Path, dest: Path) -> None:
    temp_path = dest.with_name(dest.name + f".restore{uuid.uuid4().hex[:8]}")
    try:
        shutil.copy2(backup_path, temp_path)
        temp_path.replace(dest)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _verify_restore(backup_path: Path, dest: Path) -> None:
    if _sha256_file(backup_path) != _sha256_file(dest):
        raise RollbackVerificationError(
            f"Verifikasi restore gagal: SHA {_sha256_file(dest)} != backup {_sha256_file(backup_path)}"
        )


def _unresolved_transactions(journal: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    unresolved_statuses = {"pending", "kb_written", "rollback_failed"}
    return [
        (tid, rec) for tid, rec in journal.items()
        if rec.get("status") in unresolved_statuses
    ]


def recover_pending_transaction(
    symptoms_path: str | Path | None = None,
    integrations_path: str | Path | None = None,
    backup_dir: str | Path | None = None,
    journal_path: str | Path | None = None,
) -> dict[str, Any]:
    symptoms_path = Path(symptoms_path) if symptoms_path else DEFAULT_SYMPTOMS_PATH
    integrations_path = Path(integrations_path) if integrations_path else DEFAULT_INTEGRATIONS_PATH
    backup_dir = Path(backup_dir) if backup_dir else DEFAULT_BACKUP_DIR
    journal_path = Path(journal_path) if journal_path else DEFAULT_JOURNAL_PATH

    try:
        journal = _load_journal(journal_path)
    except (ValueError, OSError) as exc:
        return {
            "blocked": True,
            "action": "blocked",
            "reason": "journal_unreadable",
            "message": f"Journal integrasi rusak/tidak dapat dibaca: {journal_path}. Perbaiki atau hapus journal sebelum melanjutkan.",
            "actions": [],
            "blocked_details": {"journal_path": str(journal_path), "error": str(exc)},
        }

    unresolved = _unresolved_transactions(journal)
    if not unresolved:
        return {"blocked": False, "action": "none", "reason": "no_unresolved", "message": "", "actions": []}

    for tid, rec in unresolved:
        if rec.get("status") == "rollback_failed":
            return {
                "blocked": True,
                "action": "blocked",
                "reason": "rollback_failed",
                "message": (
                    f"Transaksi {tid} gagal rollback. Backup: {rec.get('backup_path')}. "
                    "Integrasi diblokir hingga pemulihan manual. Jangan hapus backup."
                ),
                "actions": [],
                "blocked_details": {"transaction_id": tid, "backup_path": rec.get("backup_path")},
            }

    try:
        kb_data = _load_symptoms(symptoms_path)
    except (FileNotFoundError, json.JSONDecodeError, KnowledgeBaseValidationError, ValueError) as exc:
        return {
            "blocked": True,
            "action": "blocked",
            "reason": "kb_unreadable",
            "message": f"Knowledge Base tidak dapat dibaca: {exc}",
            "actions": [],
            "blocked_details": {"error": str(exc)},
        }

    try:
        log = load_integration_log(integrations_path)
    except IntegrationLogError:
        return {
            "blocked": True,
            "action": "blocked",
            "reason": "log_unreadable",
            "message": "Log integrasi tidak dapat dibaca. Integrasi diblokir hingga log diperbaiki.",
            "actions": [],
            "blocked_details": {"integrations_path": str(integrations_path)},
        }

    symptoms = _symptom_map(kb_data)

    actions_taken = []
    for tid, rec in sorted(unresolved, key=lambda x: x[1].get("started_at", "")):
        status = rec.get("status", "pending")
        pid = rec.get("proposal_id")
        sid = rec.get("symptom_id")
        if not pid or not sid:
            continue

        kb_has = sid in symptoms
        log_has = pid in load_integration_log(integrations_path) and load_integration_log(integrations_path)[pid].get("symptom_id") == sid

        if kb_has:
            sym = symptoms.get(sid)
            if not sym or sym.get("proposal_id") != pid:
                return {
                    "blocked": True,
                    "action": "blocked",
                    "reason": "foreign_symptom",
                    "message": f"Symptom {sid} sudah ada di KB tetapi proposal_id tidak cocok ({sym.get('proposal_id') if sym else 'none'} vs {pid}). Integrasi diblokir.",
                    "actions": [],
                    "blocked_details": {"symptom_id": sid, "proposal_id": pid},
                }

        if kb_has and (pid in load_integration_log(integrations_path) and load_integration_log(integrations_path)[pid].get("symptom_id") == sid):
            # forward recovery: finalize log if needed
            # Check log
            if not (pid in load_integration_log(integrations_path) and load_integration_log(integrations_path)[pid].get("symptom_id") == sid):
                try:
                    new_log = dict(load_integration_log(integrations_path))
                    new_log[pid] = {
                        "proposal_id": pid,
                        "symptom_id": sid,
                        "categories": rec.get("categories"),
                        "integrated_at": rec.get("integrated_at"),
                        "symptoms_target": str(symptoms_path),
                        "backup_path": rec.get("backup_path"),
                        "references": rec.get("references"),
                    }
                    _atomic_write_json(integrations_path, new_log)
                except OSError as exc:
                    return {
                        "blocked": True,
                        "action": "blocked",
                        "reason": "log_finalize_failed",
                        "message": f"Gagal memfinalisasi log: {exc}. Integrasi diblokir.",
                        "actions": [],
                        "blocked_details": {"transaction_id": tid, "error": str(exc)},
                    }
            # mark committed
            journal = _load_journal(journal_path)
            journal[tid].update(status="committed", recovered=True, updated_at=_now_iso())
            _save_journal(journal_path, journal)
            return {"blocked": False, "action": "recovered", "actions": [("commit", tid)]}
        elif not kb_has and not log_has:
            # aborted
            journal = _load_journal(journal_path)
            journal[tid].update(status="aborted", recovered=True, updated_at=_now_iso())
            _save_journal(journal_path, journal)
            return {"blocked": False, "action": "recovered", "actions": [("abort", tid)]}
        elif kb_has and not log_has:
            # forward complete log
            try:
                new_log = dict(load_integration_log(integrations_path))
                new_log[pid] = {
                    "proposal_id": pid,
                    "symptom_id": sid,
                    "categories": rec.get("categories"),
                    "integrated_at": rec.get("integrated_at"),
                    "symptoms_target": str(symptoms_path),
                    "backup_path": rec.get("backup_path"),
                    "references": rec.get("references"),
                }
                _atomic_write_json(integrations_path, new_log)
                journal = _load_journal(journal_path)
                journal[tid].update(status="committed", log_written=True, log_finalized=True, updated_at=_now_iso())
                _save_journal(journal_path, journal)
                return {"blocked": False, "action": "recovered", "actions": [("forward_log", tid)]}
            except OSError as exc:
                return {
                    "blocked": True,
                    "action": "blocked",
                    "reason": "log_finalize_failed",
                    "message": f"Gagal memfinalisasi log: {exc}. Integrasi diblokir.",
                    "actions": [],
                    "blocked_details": {"transaction_id": tid, "error": str(exc)},
                }
        else:  # !kb_has and log_has
            return {
                "blocked": True,
                "action": "blocked",
                "reason": "log_without_kb",
                "message": f"Log menyarankan {pid} terintegrasi (symptom {sid}) tetapi KB tidak memiliki symptom tersebut. Integrasi diblokir.",
                "actions": [],
                "blocked_details": {"symptom_id": sid, "proposal_id": pid},
            }

    return {"blocked": False, "action": "recovered", "actions": []}


# ==================== File Locking ====================

@contextmanager
def _integration_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_file = open(lock_path, "a+b")
    try:
        _acquire_os_lock(lock_file)
        yield
    finally:
        _release_os_lock(lock_file)
        lock_file.close()


def _acquire_os_lock(lock_file):
    if os.name == "nt":
        import msvcrt
        lock_file.seek(0)
        if os.fstat(lock_file.fileno()).st_size < 1:
            lock_file.write(b"\0")
            lock_file.flush()
            lock_file.seek(0)
        try:
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise IntegrationLockError("Gagal memperoleh lock integrasi (proses lain sedang berjalan).") from exc
    else:
        import fcntl
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise IntegrationLockError("Gagal memperoleh lock integrasi (proses lain sedang berjalan).") from exc


def _release_os_lock(lock_file):
    try:
        if os.name == "nt":
            import msvcrt
            try:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        else:
            import fcntl
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
    except OSError:
        pass


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path, *, missing_is_empty: bool) -> dict[str, Any]:
    if not path.exists():
        if missing_is_empty:
            return {}
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"File '{path}' bukan objek JSON yang valid.")
    return data


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp{uuid.uuid4().hex[:8]}")
    try:
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        temp_path.replace(path)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _load_journal(journal_path: Path) -> dict[str, Any]:
    if not journal_path.exists():
        return {}
    try:
        data = json.loads(journal_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        raise ValueError(f"Journal rusak/tidak dapat dibaca: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Journal bukan objek JSON yang valid.")
    return data


def _save_journal(journal_path: Path, journal: dict[str, Any]) -> None:
    _atomic_write_json(journal_path, journal)


def _unique_backup_path(src: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    candidate = backup_dir / f"{src.stem}.{stamp}{src.suffix}"
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{src.stem}.{stamp}_{counter}{src.suffix}"
        counter += 1
    return candidate


def _backup_file(src: Path, backup_dir: Path) -> Path:
    backup_path = _unique_backup_path(src, backup_dir)
    if backup_path.exists():
        raise FileExistsError(backup_path)
    shutil.copy2(src, backup_path)
    return backup_path


def _restore_from_backup(backup_path: Path, dest: Path) -> None:
    temp_path = dest.with_name(dest.name + f".restore{uuid.uuid4().hex[:8]}")
    try:
        shutil.copy2(backup_path, temp_path)
        temp_path.replace(dest)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _verify_restore(backup_path: Path, dest: Path) -> None:
    if _sha256_file(backup_path) != _sha256_file(dest):
        raise RollbackVerificationError(
            f"Verifikasi restore gagal: SHA {_sha256_file(dest)} != backup {_sha256_file(backup_path)}"
        )


def _unresolved_transactions(journal: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    unresolved_statuses = {"pending", "kb_written", "rollback_failed"}
    return [
        (tid, rec) for tid, rec in journal.items()
        if rec.get("status") in unresolved_statuses
    ]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path, *, missing_is_empty: bool) -> dict[str, Any]:
    if not path.exists():
        if missing_is_empty:
            return {}
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"File '{path}' bukan objek JSON yang valid.")
    return data


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp{uuid.uuid4().hex[:8]}")
    try:
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        temp_path.replace(path)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _load_journal(journal_path: Path) -> dict[str, Any]:
    if not journal_path.exists():
        return {}
    try:
        data = json.loads(journal_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        raise ValueError(f"Journal rusak/tidak dapat dibaca: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Journal bukan objek JSON yang valid.")
    return data


def _save_journal(journal_path: Path, journal: dict[str, Any]) -> None:
    _atomic_write_json(journal_path, journal)


def _unique_backup_path(src: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    candidate = backup_dir / f"{src.stem}.{stamp}{src.suffix}"
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{src.stem}.{stamp}_{counter}{src.suffix}"
        counter += 1
    return candidate


def _backup_file(src: Path, backup_dir: Path) -> Path:
    backup_path = _unique_backup_path(src, backup_dir)
    if backup_path.exists():
        raise FileExistsError(backup_path)
    shutil.copy2(src, backup_path)
    return backup_path


def _restore_from_backup(backup_path: Path, dest: Path) -> None:
    temp_path = dest.with_name(dest.name + f".restore{uuid.uuid4().hex[:8]}")
    try:
        shutil.copy2(backup_path, temp_path)
        temp_path.replace(dest)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _verify_restore(backup_path: Path, dest: Path) -> None:
    if _sha256_file(backup_path) != _sha256_file(dest):
        raise RollbackVerificationError(
            f"Verifikasi restore gagal: SHA {_sha256_file(dest)} != backup {_sha256_file(backup_path)}"
        )


def _unresolved_transactions(journal: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    unresolved_statuses = {"pending", "kb_written", "rollback_failed"}
    return [
        (tid, rec) for tid, rec in journal.items()
        if rec.get("status") in unresolved_statuses
    ]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path, *, missing_is_empty: bool) -> dict[str, Any]:
    if not path.exists():
        if missing_is_empty:
            return {}
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"File '{path}' bukan objek JSON yang valid.")
    return data


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp{uuid.uuid4().hex[:8]}")
    try:
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        temp_path.replace(path)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise

