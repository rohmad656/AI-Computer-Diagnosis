# Dokumentasi Final Tahap 3: Knowledge Integration & Free-text Analysis

**Versi**: 1.0  
**Tanggal**: 2026-12-11  
**Status**: FINAL — Tahap 3.1–3.9.3 SELESAI

---

## 1. Pendahuluan dan Tujuan Tahap 3

Tahap 3 bertujuan mengembangkan sistem **Knowledge Integration** yang memungkinkan sistem diagnosis menerima input teks bebas dari pengguna, menganalisisnya terhadap Knowledge Base lokal, memberikan panduan offline (fallback), mengelola usulan pengetahuan baru (Knowledge Proposal), dan mengintegrasikannya ke Knowledge Base secara terkontrol — tanpa mengganggu mekanisme diagnosis Uniform Cost Search (UCS) yang sudah ada.

### Ruang Lingkup Tahap 3

| Tahap | Cakupan |
|-------|---------|
| **3.1** | Free-text Symptom Integration (`symptom_matcher.py`) |
| **3.2** | Local Knowledge Assessment (`research_local.py`) |
| **3.3** | Offline Guidance (`research_guidance.py`) |
| **3.4** | External Research Provider (`research_official_docs.py`, `research_provider.py`) |
| **3.5** | Guidance Engine & Citation (`research_engine.py`) |
| **3.6** | Knowledge Proposal Queue (`knowledge_proposals.py`) |
| **3.7** | Knowledge Integration (`knowledge_integration.py`) |
| **3.8** | Runtime Artifact Isolation & Recovery Safety |
| **3.9** | Final Consistency Audit |

---

## 2. Arsitektur Keseluruhan

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         AI Computer Diagnosis System                        │
├─────────────────────────────────────────────────────────────────────────────┤
│  Free-text Input → Symptom Matcher → Local Assessment → Guidance Engine    │
│        ↓                                                                   │
│  Knowledge Proposal Queue ← Review/Approve → Knowledge Integration         │
│        ↓                                                                   │
│  Knowledge Base (symptoms.json) ←→ UCS Diagnosis Engine                   │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Komponen Utama

| Modul | File | Fungsi Utama |
|-------|------|--------------|
| Symptom Matcher | `core/symptom_matcher.py` | Free-text parsing, BSOD validation, alias matching, negation handling |
| Local Assessment | `core/research_local.py` | Known/Partial/Unknown assessment, category mapping |
| Offline Guidance | `core/research_guidance.py` | Topic detection, safe fallback guidance, cost estimation |
| External Research | `core/research_official_docs.py`, `research_provider.py` | Official Docs Provider (disabled by default), SSRF protection |
| Guidance Engine | `core/research_engine.py` | Orchestrates local + offline + external research |
| Knowledge Proposals | `core/knowledge_proposals.py` | Proposal model, queue, atomic storage, recovery |
| Knowledge Integration | `core/knowledge_integration.py` | Preview, validation, integration, journal, recovery, locking |
| UI Integration | `app.py` | Panel input, preview, queue management, integration UI |

---

## 3. Free-text Symptom Integration

### File: `core/symptom_matcher.py`, `app.py`

### Fungsi Utama

| Fungsi | Deskripsi |
|--------|-----------|
| `normalize_text()` | Lowercase, strip, collapse whitespace, hapus tanda baca |
| `match_bsod_code()` | Validasi kode BSOD (nama/hex), conflict detection, no-code detection |
| `match_free_text()` | Alias matching dengan word-boundary, negation per klausa |
| `suggest_symptoms_from_text()` | Gabungkan BSOD + free-text, return kandidat + match_status |
| `create_user_defined_symptom()` | Buat gejala custom dari deskripsi user, category inference |

### Fitur Keamanan

| Fitur | Implementasi |
|-------|--------------|
| **Negasi per klausa** | `_split_clauses()` + `_clause_has_negation()` — negasi hanya berlaku dalam klausa yang sama |
| **BSOD validation** | `validate_bsod_code()` — nama/hex, conflict detection, no-code phrases |
| **Alias matching** | `ALIAS_MAP` dengan word-boundary regex, longest-first matching |
| **Negasi BSOD** | `_NO_CODE_VALUES` frozenset untuk frasa "tidak ada kode" |

### Integrasi UI (`app.py`)

- Panel `render_free_text_panel()` dengan input teks + BSOD input
- Tombol "Analisis Masalah" memicu `suggest_symptoms_from_text()` + `create_user_defined_symptom()`
- Hasil ditampilkan: kandidat gejala bawaan (dengan konfirmasi), gejala custom (dengan kategori selection)
- `merge_symptom_ids()` mencegah duplikasi gejala di session

---

## 4. Local Knowledge Assessment

### File: `core/research_local.py`, `core/research_models.py`

### Model Data

```python
@dataclass
class LocalKnowledgeAssessment:
    knowledge_status: str          # KNOWN / PARTIAL / UNKNOWN
    original_text: str
    matched_symptom_ids: list[str]
    suggested_symptom_ids: list[str]
    related_categories: list[str]
    available_tests: list[str]
    available_recommendations: list[str]
    missing_coverage: list[str]
    clarification_needed: bool
    explanation: str
    match_status: str              # match / partial_match / no_match
    negated_aliases: list[str]
```

### Logika Assessment (`assess_local_knowledge()`)

| Kondisi | Status | Penjelasan |
|---------|--------|------------|
| Tidak ada gejala/kategori | `UNKNOWN` | `missing_coverage: ["no_local_symptom"]` |
| Ada gejala tapi tidak ada kategori valid | `UNKNOWN` | `missing_coverage: ["no_related_categories"]` |
| Kategori ada tapi test/rekomendasi kurang | `PARTIAL` | `missing_coverage: ["missing_tests", "missing_recommendations"]` |
| Match status `partial_match` | `PARTIAL` | `missing_coverage: ["ambiguous_match"]` |
| Custom symptom only (no builtin) | `PARTIAL` | `missing_coverage: ["custom_symptom_only"]` |
| BSOD recognized ATAU match_status=match, DAN coverage lengkap | `KNOWN` | Coverage penuh |

---

## 5. Offline Guidance

### File: `core/research_guidance.py`, `core/research_models.py`

### Model Data

```python
@dataclass
class OfflineGuidance:
    summary: str
    checks: list[str]
    solutions: list[str]
    safety_warnings: list[str]
    clarifying_questions: list[str]
    confidence: str = "low"
    limitations: list[str]
    is_diagnosis: bool = False          # SELALU False
    ucs_eligible: bool = False          # SELALU False
    sources: list[dict] = field(default_factory=list)
    source_status: str = "local_fallback"
    status_note: str = "Panduan ini berasal dari fallback lokal..."
    knowledge_status: str = UNKNOWN
    topic: str = "unknown"
    possible_causes: list[str] = field(default_factory=list)
    cost_estimate: dict = field(default_factory=dict)
```

### Topic Detection (`_detect_topic()`)

| Prioritas | Topic | Trigger |
|-----------|-------|---------|
| 1 | `liquid` | Keywords: "terkena air", "kena air", "cairan", "water", "liquid", "minuman", "kopi", "teh", "soda", "tumpah", "tersiram", "terendam", "basah", "kebasahan" |
| 2 | `storage` | Kategori `storage_disk` |
| 3 | `thermal` | Kategori `overheating` |
| 4 | `power` | Keywords: "power", "daya", "charger", "baterai", "tombol", "tidak menyala", "tidak mau menyala", "mati total" |
| 5 | `display` | Keywords: "layar", "monitor", "hitam", "blank", "kedip", "flicker", "display" |
| 6 | `thermal` | Keywords: "panas", "overheat", "suhu", "kipas", "fan", "thermal", "mati mendadak", "shutdown" |
| 7 | `storage` | Keywords: "disk", "hardisk", "hdd", "ssd", "penyimpanan", "file", "boot", "chkdsk", "freeze", "lemot" |
| Default | `unknown` | Tidak cocok kategori manapun |

### Fitur Keamanan Guidance Liquid

| Perlindungan | Implementasi |
|--------------|--------------|
| **Larang menyalakan** | "Jangan mencoba menyalakan atau mengisi daya laptop kembali setelah terkena cairan" |
| **Larang charger** | "Jangan menghubungkan kembali charger untuk menguji apakah laptop menyala" |
| **Larang lepas baterai sendiri** | "Jangan melepas baterai internal sendiri; serahkan pembongkaran pada teknisi" |
| **Larang panas langsung** | "Jangan mengeringkan dengan panas langsung (hair dryer, setrika, oven, atau sinar matahari terik)" |
| **Tidak klaim pasti** | Semua `possible_causes` berawali "Kemungkinan..." |

### Cost Estimation

```python
cost_estimate = {
    "status": "not_estimated",
    "currency": "IDR",
    "label": "Belum dapat diestimasikan",
    "breakdown": {
        "inspection": "Belum dapat diestimasikan",
        "replacement": "Belum dapat diestimasikan",
        "repair": "Belum dapat diestimasikan"
    },
    "depends_on": [...],  # komponen yang mempengaruhi biaya
    "reason": "Belum tersedia data harga komponen dan jasa yang dapat ditelusuri...",
    "inspection_required": True,
    "note": "Biaya merupakan perkiraan yang bergantung pada merek, model laptop, ketersediaan komponen, dan jasa teknisi."
}
```

---

## 6. External Research Provider

### File: `core/research_provider.py`, `core/research_official_docs.py`

### Arsitektur Provider

```python
class ResearchProvider(ABC):
    @property @abstractmethod def name(self) -> str
    @property @abstractmethod def enabled(self) -> bool
    @abstractmethod def search(self, query: str) -> ResearchResult
```

### OfficialDocsProvider

| Konfigurasi | Nilai |
|-------------|-------|
| **Domain Allowlist** | `learn.microsoft.com`, `support.microsoft.com` |
| **Default Enabled** | `False` (disabled by default) |
| **Max Results** | 5 |
| **Max Response Size** | 1 MB |
| **Snippet Max Length** | 500 chars |
| **Connect Timeout** | 5 detik |
| **Read Timeout** | 10 detik |
| **Max Total Timeout** | 30 detik |
| **Max Redirects** | 3 |
| **User Agent** | `AI-Computer-Diagnosis/1.0 (Research; +https://github.com/...)` |

### Keamanan SSRF

| Proteksi | Implementasi |
|----------|--------------|
| **Domain Allowlist** | Exact match `OFFICIAL_DOMAINS` tuple |
| **HTTPS Only** | Skema wajib `https` |
| **No Credentials** | Tolak URL dengan username/password |
| **No IP Literal** | Tolak hostname berupa IP literal |
| **DNS Validation** | `_resolve_hostname_safe()` — reject private/internal IP |
| **Port Validation** | Hanya port 443 (default HTTPS) |
| **Redirect Handling** | `_SafeRedirectHandler` — validasi per hop, max 3, loop detection |
| **Content-Type** | Allowlist: `text/html`, `application/xhtml+xml`, `application/json` |
| **Response Size** | Max 1MB (pre-decode + post-decode check) |

### PII Redaction (`_normalize_query()`)

| Pola | Replacement |
|------|-------------|
| Serial numbers | ` [SERIAL] ` |
| Email addresses | ` [EMAIL] ` |
| Phone (ID format) | ` [PHONE] ` |
| Windows paths | ` [WINPATH] ` |
| Unix paths | ` [UNIXPATH] ` |
| Tokens/credentials | ` key=[REDACTED] ` |
| UUIDs | ` [UUID] ` |

### Default State

```python
def get_default_external_provider() -> OfficialDocsProvider:
    return create_official_docs_provider(enabled=False)  # DISABLED BY DEFAULT
```

---

## 7. Guidance Engine & Citation

### File: `core/research_engine.py`, `app.py`

### Alur `GuidanceEngine.build_guidance()`

```python
def build_guidance(text, bsod_code, enable_external_research=False):
    # 1. Local Knowledge Assessment
    assessment = self._assess_local(text, bsod_code)
    
    # 2. Offline Guidance (untuk PARTIAL/UNKNOWN)
    offline_guidance = None
    if assessment.knowledge_status in (PARTIAL, UNKNOWN):
        offline_guidance = build_offline_guidance(assessment)
    
    # 3. External Research (hanya jika ENABLED + provider + PARTIAL/UNKNOWN)
    research_result = None
    citations = []
    if enable_external_research and self.external_provider and \
       assessment.knowledge_status in (PARTIAL, UNKNOWN):
        research_result = self._perform_external_research(text, bsod_code)
        if research_result and research_result.is_success():
            citations = self._extract_citations(research_result)
    
    return GuidanceResult(
        knowledge_status=assessment.knowledge_status,
        local_assessment=assessment,
        offline_guidance=offline_guidance,
        research_result=research_result,
        citations=citations,
        guidance_status=...,
        explanation=...
    )
```

### Citation Model

```python
@dataclass
class Citation:
    title: str
    source_name: str
    source_domain: str
    url: str
    snippet: str = ""
    confidence: str = "low"  # "medium" untuk official, "low" untuk mock
```

### Citation Extraction

```python
def _extract_citations(self, research_result):
    for item in research_result.results:
        citations.append(Citation(
            title=item.title,
            source_name=item.source_name,
            source_domain=item.source_type,  # "official" untuk Microsoft Learn
            url=item.url,
            snippet=item.snippet,
            confidence="medium" if item.source_type == "official" else "low"
        ))
```

### Default Behavior

- `enable_external_research=False` default
- `get_default_external_provider()` returns `OfficialDocsProvider(enabled=False)`
- `create_guidance_engine(..., external_provider=None)` default

---

## 8. Knowledge Proposal Queue

### File: `core/knowledge_proposals.py`, `app.py`

### Model Proposal

```python
@dataclass
class KnowledgeProposal:
    title: str
    description: str
    proposal_id: str = field(default_factory=lambda: uuid.uuid4()[:8])
    category: str = ""
    symptoms: list[str] = field(default_factory=list)
    suggested_checks: list[str] = field(default_factory=list)
    suggested_solutions: list[str] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    source_type: str = "local_guidance"  # atau "external_research"
    status: str = "pending"  # pending / approved / needs_revision / rejected
    created_at: str = field(default_factory=datetime.now().isoformat)
    updated_at: str = field(default_factory=datetime.now().isoformat)
    review_note: str = ""
```

### Proposal Status

| Status | Deskripsi |
|--------|-----------|
| `pending` | Baru dibuat, menunggu review |
| `approved` | Disetujui, siap untuk integrasi eksplisit |
| `needs_revision` | Perlu revisi, catatan reviewer disimpan |
| `rejected` | Ditolak, catatan reviewer disimpan |

### Queue Operations

| Operasi | Deskripsi |
|---------|-----------|
| `add(proposal)` | Atomic write, rollback on failure |
| `get(id)` | Ambil proposal by ID |
| `get_all()` | Semua proposal, terbaru dulu |
| `get_by_status(status)` | Filter by status |
| `update_status(id, status, review_note)` | Atomic update + review_note |
| `update(id, **kwargs)` | Generic update |
| `delete(id)` | Hapus proposal |
| `get_stats()` | Count per status + total |

### Storage

- File: `data/knowledge_proposals.json`
- Format: JSON object dengan `proposal_id` sebagai key
- Atomic write: temp file (`.tmp`) → `replace()`
- Rollback: in-memory snapshot → restore on OSError
- `ProposalStorageError` raised when storage corrupt/unreadable

### UI Integration (`app.py`)

| Komponen | Fungsi |
|----------|--------|
| `render_save_proposal_button()` | Tombol "Simpan sebagai Proposal Pengetahuan" — hanya muncul saat `GuidanceResult` ada |
| `render_proposal_queue_section()` | Expander dengan stats, filter status, tabel, detail, review actions |
| `render_integration_panel()` | Preview integrasi + tombol "Integrasikan ke Knowledge Base" (hanya approved) |
| Deduplikasi | `_proposal_signature()` berbasis title+description+symptoms+category |

---

## 9. Knowledge Integration

### File: `core/knowledge_integration.py`, `app.py`

### Alur Integrasi

```
1. Preview (read-only)
   ↓
2. Validation (proposal approved, kategori valid, checks/solutions ada, no definitive claims)
   ↓
3. Explicit User Action: Klik "Integrasikan ke Knowledge Base"
   ↓
4. Lock acquisition (cross-platform)
   ↓
3. Recovery pending transactions
   ↓
4. Load KB & Log (fresh)
   ↓
5. Validation (fresh)
   ↓
4. Backup KB (unique timestamp)
   ↓
5. Journal: transaction start (pending)
   ↓
5. Write KB (atomic) + re-validate
   ↓
6. Journal: kb_written=True
   ↓
6. Write integration log (atomic)
   ↓
7. Journal: committed
   ↓
8. Success
```

### Data Structures

**Journal Entry:**
```json
{
  "transaction_id": "abc123",
  "proposal_id": "prop-123",
  "symptom_id": "sym_integrated_xxx",
  "status": "pending|kb_written|committed|aborted|rollback_failed",
  "phase": "backup_done|kb_written|committed",
  "kb_sha_before": "sha256...",
  "kb_sha_after": "sha256...",
  "backup_path": "...",
  "categories": [...],
  "references": [...],
  "integrated_at": "2026-12-11T09:00:00",
  "started_at": "...",
  "updated_at": "...",
  "kb_written": true,
  "log_written": true
}
```

**Integration Log Entry:**
```json
{
  "proposal_id": "prop-123",
  "symptom_id": "sym_integrated_xxx",
  "categories": ["overheating"],
  "integrated_at": "2026-12-11T09:00:00",
  "symptoms_target": "data/symptoms.json",
  "backup_path": "data/runtime/knowledge_integration/backups/symptoms.20261211T090000.json",
  "references": [...]
}
```

### Recovery (`recover_pending_transaction`)

| Kondisi | Aksi |
|---------|------|
| Journal corrupt/unreadable | **Block** — "Perbaiki atau hapus journal" |
| Status `rollback_failed` | **Block** — "Integrasi diblokir hingga pemulihan manual" |
| KB has symptom + log has record | **Committed** → finalize log if needed |
| KB no symptom + log no record | **Aborted** → mark aborted |
| KB has symptom + log missing | **Forward-complete log** → mark committed |
| KB no symptom + log has record | **Block** — "Log tanpa KB" (inkonsisten) |
| Symptom exists tapi proposal_id mismatch | **Block** — "Foreign symptom" |

### Rollback & Verification

```python
def _restore_from_backup(backup_path, dest):
    # Atomic: copy to .restore<TMP> → replace()

def _verify_restore(backup_path, dest):
    if sha256(backup) != sha256(dest):
        raise RollbackVerificationError("SHA mismatch")
```

---

## 10. Runtime Artifact Isolation

### Default Paths (Stage 3.9.2)

| Konstanta | Path Baru |
|-----------|-----------|
| `RUNTIME_DIR` | `data/runtime/knowledge_integration/` |
| `DEFAULT_JOURNAL_PATH` | `data/runtime/knowledge_integration/journal.json` |
| `DEFAULT_LOCK_PATH` | `data/runtime/knowledge_integration/integration.lock` |
| `DEFAULT_INTEGRATIONS_PATH` | `data/runtime/knowledge_integration/integrations.json` |
| `DEFAULT_BACKUP_DIR` | `data/runtime/knowledge_integration/backups/` |

### .gitignore
```
data/runtime/
```

### Parameter Override

Semua path dapat dioverride via parameter fungsi:
```python
integrate_proposal(proposal, 
    symptoms_path=..., 
    integrations_path=..., 
    journal_path=..., 
    lock_path=..., 
    backup_dir=...)
```

---

## 11. Recovery, Journal, Locking, Rollback

### Journal Transaction Lifecycle

```
pending → kb_written → committed
         ↘
         aborted (jika gagal sebelum KB written)
         ↘
         rollback_failed (jika restore gagal) → BLOCKED
```

### Locking (Cross-Platform)

```python
@contextmanager
def _integration_lock(lock_path):
    # Windows: msvcrt.locking(LK_NBLCK)
    # POSIX: fcntl.flock(LOCK_EX | LOCK_NB)
    try:
        yield
    finally:
        # release lock
```

### Atomic Write Pattern

```python
def _atomic_write_json(path, data):
    temp_path = path.with_name(path.name + f".tmp{uuid.uuid4().hex[:8]}")
    with temp_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    temp_path.replace(path)  # Atomic on POSIX
```

---

## 12. Integrasi dengan UCS

### Pemisahan Tanggung Jawab

| Komponen | Tanggung Jawab |
|----------|----------------|
| **UCS Engine** (`core/ucs.py`, `core/diagnosis.py`) | Algoritma pencarian biaya minimum, diagnosis berbasis gejala terkonfirmasi |
| **Knowledge Integration** | Menambah gejala baru ke `symptoms.json` (hanya metadata) |
| **Guidance/Research** | Memberikan panduan, BUKAN diagnosis |

### Pemisahan Data

| Data | File | Digunakan Oleh |
|------|------|----------------|
| Gejala (symptoms) | `data/symptoms.json` | UCS + Knowledge Integration |
| Test Diagnostik | `data/diagnostic_tests.json` | Hanya UCS |
| Cost UCS | `test["cost"]` (1-5) | UCS priority queue |
| Estimasi Biaya | `cost_estimate` di guidance | Hanya informasi, **bukan** UCS cost |
| Checks/Solutions | Metadata proposal | Hanya informasi, **bukan** diagnostic test |

### Pemisahan Diagnosis vs Guidance

```python
@dataclass
class OfflineGuidance:
    is_diagnosis: bool = False      # SELALU False
    ucs_eligible: bool = False      # SELALU False
    source_status: str = "local_fallback"
    status_note: "Panduan ini berasal dari fallback lokal, bukan riset eksternal. Panduan bukan diagnosis dan tidak digunakan oleh UCS."
```

---

## 13. Feature Flag & Konfigurasi

| Konstanta | Nilai | Lokasi |
|-----------|-------|--------|
| `ENABLE_RESEARCH_GUIDANCE` | `False` | `app.py:63` |
| `OfficialDocsProvider.enabled` | `False` (default) | `create_official_docs_provider(enabled=False)` |
| `get_default_external_provider()` | Returns disabled provider | `research_engine.py` |
| `enable_external_research` param | `False` default | `GuidanceEngine.build_guidance()` |

**Semua external research DISABLED by default. Aktivasi hanya via eksplisit:**
```python
create_official_docs_provider(enabled=True)
# atau
GuidanceEngine(..., external_provider=provider, enable_external_research=True)
```

---

## 14. Pengujian dan Hasil Evaluasi

### Test Suite

| Suite | Jumlah Test |
|-------|-------------|
| `test_research_official_docs.py` | 79 |
| `test_diagnosis.py` | 60 |
| `test_research_engine.py` | 29 |
| `test_knowledge_integration.py` | 24 |
| `test_knowledge_proposals.py` | 23 |
| `test_free_text_guidance.py` | 23 |
| `test_bsod_validation.py` | 23 |
| `test_research_provider.py` | 21 |
| `test_knowledge_proposals_ui.py` | 19 |
| `test_free_text_integration.py` | 14 |
| `test_user_symptoms.py` | 13 |
| `test_symptom_matcher.py` | 13 |
| `test_reset.py` | 13 |
| `test_research_local.py` | 10 |
| `test_ucs.py` | 9 |
| `test_research_guidance.py` | 6 |
| `test_research_isolation.py` | 5 |
| **TOTAL** | **384** |

### Hasil Eksekusi (2026-12-11)

```
384 passed, 0 failed, 0 skipped, 82 warnings in 387.80s
```

**Warnings**: 82 — mayoritas `DeprecationWarning: datetime.utcnow()` di `core/research_provider.py:31,42` — **non-breaking**.

### Hasil Evaluasi (Baseline/Extended)

| Metrik | Baseline | Extended |
|--------|----------|----------|
| Accuracy | - | - |
| Precision | - | - |
| Recall | - | - |
| F1-Score | - | - |

*Detail evaluasi tersedia di `laporan/progres-2/04-hasil-evaluasi/`*

---

## 15. Struktur File dan Modul

```
.
├── app.py                                    # Main Streamlit app
├── core/
│   ├── __init__.py
│   ├── diagnosis.py                          # UCS diagnosis engine
│   ├── exceptions.py                         # Custom exceptions
│   ├── knowledge_base.py                     # Load/validate KB
│   ├── knowledge_integration.py              # Integration + journal + recovery
│   ├── knowledge_proposals.py                # Proposal queue
│   ├── research_engine.py                    # Guidance engine
│   ├── research_guidance.py                  # Offline guidance
│   ├── research_local.py                     # Local assessment
│   ├── research_models.py                    # Data models
│   ├── research_official_docs.py             # Official Docs Provider
│   ├── research_provider.py                  # Provider abstraction + mock
│   ├── symptom_matcher.py                    # Free-text matching
│   ├── ucs.py                                # Uniform Cost Search
│   └── exceptions.py
├── data/
│   ├── symptoms.json                         # Gejala (KB utama)
│   ├── diagnostic_tests.json                 # Test diagnostik (UCS)
│   ├── knowledge_proposals.json              # Proposal queue
│   ├── extended_dataset.json                 # Extended eval dataset
│   ├── test_cases.json                       # Test cases simulasi
│   └── runtime/                              # Runtime artifacts (gitignored)
│       └── knowledge_integration/
│           ├── journal.json
│           ├── integration.lock
│           ├── integrations.json
│           └── backups/
├── tests/                                    # 384 test cases
├── evaluation/                               # Evaluasi baseline/extended
├── laporan/
│   └── progres-2/
│       ├── 01-log-eksekusi/
│       ├── 02-screenshot/
│       ├── 03-hasil-simulasi/
│       ├── 04-hasil-evaluasi/
│       └── 05-dokumentasi-final/
│           └── FINAL_TAHAP_3.md              # (file ini)
├── .gitignore
└── DOKUMENTASI_TEKNIS_FINAL.md
```

---

## 16. Keterbatasan Sistem

### Keterbatasan Keamanan (Known Limitations)

| Kategori | Deskripsi | Mitigasi |
|----------|-----------|----------|
| **SSRF Protection** | DNS validation + allowlist, tapi **DNS rebinding** tetap mungkin jika attacker kontrol DNS | Monitoring, short TTL DNS cache |
| **URL Validation** | HTTP ditolak, HTTPS enforced, tapi **HTTP di redirect handler** masih divalidasi per hop | Validasi per redirect hop |
| **Race Condition** | File locking (fcntl/msvcrt) — **mitigasi**, bukan prevention total | OS-level advisory lock |
| **DNS Rebinding** | Validasi IP saat request, tapi IP bisa berubah setelah validasi | Short TTL, connect timeout 5s |
| **URL Validation** | HTTP ditolak di `_validate_url`, tapi redirect handler tetap memvalidasi HTTPS per hop | Validasi per redirect hop |
| **Rollback** | SHA-256 verification, tapi **restore failure** → `rollback_failed` status (block) | Manual intervention required |
| **Journal/Log Consistency** | Write-ahead journal + recovery, tapi **tidak ada 2-phase commit** atomik lintas-file | Recovery idempoten + forward-complete |
| **Duplicate Detection** | Exact normalized string only — tidak semantic similarity | Manual review untuk duplikasi semantik |
| **URL Schemes** | HTTPS enforced, HTTP ditolak | Strict HTTPS enforcement |
| **Checks/Solutions** | Metadata only — **bukan** diagnostic tests UCS | By design (tidak auto-jadi test) |

### Keterbatasan Fungsional

| Area | Keterbatasan |
|------|--------------|
| **External Research** | Disabled by default, hanya Microsoft Learn/Support |
| **Cost Estimation** | "Belum dapat diestimasikan" — tidak ada data harga Rupiah |
| **Diagnosis Claims** | Guidance **tidak pernah** mengklaim diagnosis pasti (`is_diagnosis=False`) |
| **Cost UCS vs Biaya** | Cost UCS = relative 1-5; Estimasi biaya = IDR (metadata only) |
| **Proposal Integration** | Manual explicit click required — **no auto-approve** |
| **Legacy Journal** | Journal lama di `data/knowledge_integration.journal.json` **tidak dibaca** default recovery |

---

## 17. Kesimpulan Akhir Tahap 3

### ✅ TAHAP 3.1–3.9.3 SELESAI

| Kriteria | Status |
|----------|--------|
| **Fungsionalitas Lengkap** | ✅ 384/384 test passed |
| **Data Integrity** | ✅ Hash 5 file utama 100% match |
| **UCS Integration** | ✅ Tidak ada regresi, cost separation terjaga |
| **Security** | ✅ SSRF protection, atomic write, rollback, lock, journal |
| **Feature Flag** | ✅ `ENABLE_RESEARCH_GUIDANCE=False` maintained |
| **External Research** | ✅ Disabled by default, explicit activation only |
| **Runtime Isolation** | ✅ `data/runtime/knowledge_integration/` + `.gitignore` |
| **Recovery & Rollback** | ✅ Write-ahead journal, SHA-256 verify, cross-platform lock |
| **Documentation** | ✅ Lengkap di `laporan/progres-2/05-dokumentasi-final/FINAL_TAHAP_3.md` |
| **Git Integrity** | ✅ Hash unchanged, no destructive ops |

### Catatan Penting

1. **Data asli tidak termodifikasi** — Hash 5 file utama identik sebelum/sesudah audit
2. **Journal lama** (`data/knowledge_integration.journal.json`) **tidak dibaca** oleh recovery default (path berbeda)
3. **Runtime artifacts** terisolasi di `data/runtime/knowledge_integration/` + di-ignore Git
4. **External research disabled by default** — aktifkan eksplisit jika diperlukan
4. **UCS tidak termodifikasi** — cost, algorithm, evidence mapping tetap utuh

---

## 📋 File Terkait

| File | Deskripsi |
|------|-----------|
| `DOKUMENTASI_TEKNIS_FINAL.md` | Dokumentasi teknis detail arsitektur & API |
| `laporan/progres-2/05-dokumentasi-final/FINAL_TAHAP_3.md` | File ini (dokumentasi final) |
| `laporan/progres-2/01-log-eksekusi/` | Log eksekusi & validasi |
| `laporan/progres-2/03-hasil-simulasi/` | 7 skenario simulasi |
| `laporan/progres-2/04-hasil-evaluasi/` | Hasil evaluasi baseline/extended |

---

**Status Final**: ✅ **TAHAP 3.1–3.9.3 SELESAI** — Siap untuk tahap selanjutnya (jika ada).

---

*Dokumen ini dibuat berdasarkan audit read-only terhadap implementasi aktual dan hasil pengujian 384 test passed. Tidak ada modifikasi kode atau data selama pembuatan dokumen ini.*