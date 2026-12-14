# AUDIT KOMPATIBILITAS 52 SKENARIO TAK LAZIM

**Tanggal Audit:** 2026-12-11  
**Proyek:** AI Computer Diagnosis  
**Mode Audit:** READ-ONLY  

---

## 1. RINGKASAN STATUS AUDIT

### Status Keseluruhan: **NOT AVAILABLE** (Aset belum tersedia)

| Aset yang Dibutuhkan | Status | Catatan |
|---------------------|--------|---------|
| `skenario_tak_lazim.json` | ❌ **NOT AVAILABLE** | File tidak ditemukan di repository |
| `jalankan_skenario.py` | ❌ **NOT AVAILABLE** | File tidak ditemukan |
| `hasil_skenario.csv` | ❌ **NOT AVAILABLE** | File tidak ditemukan |
| `tests/test_unusual_scenarios.py` | ❌ **NOT AVAILABLE** | File tidak ditemukan |
| `apayangdibutuhkan.md` | ❌ **NOT AVAILABLE** | File referensi tidak ditemukan |

**Kesimpulan:** Semua aset yang dibutuhkan untuk 52 skenario tak lazim **belum tersedia** di repository. Tidak ada file JSON skenario, runner, atau test yang tersedia.

---

## 2. AUDIT STRUKTUR DAN DATA SKENARIO

### Status Data Skenario
| File | Status | Catatan |
|------|--------|---------|
| `skenario_tak_lazim.json` | ❌ NOT AVAILABLE | File tidak ditemukan di root maupun di `evaluation/` |
| `jalankan_skenario.py` | ❌ NOT AVAILABLE | Runner belum dibuat |
| `hasil_skenario.csv` | ❌ NOT AVAILABLE | File output belum ada |
| `tests/test_unusual_scenarios.py` | ❌ NOT AVAILABLE | Test file belum dibuat |

### Validasi Struktur Data (Jika Ada)
Tidak dapat dilakukan validasi struktur karena file `skenario_tak_lazim.json` **tidak ditemukan**.

### Cocokan ID Gejala dan Test ID
Karena file skenario tidak ada, tidak dapat dilakukan pencocokan ID gejala dan test ID dengan:
- `data/symptoms.json` (13 gejala bawaan)
- `data/diagnostic_tests.json` (7 test diagnostik)
- `core/knowledge_base.py`

---

## 3. AUDIT TUJUH KELOMPOK KASUS KHUSUS

Karena file skenario tidak tersedia, audit dilakukan berdasarkan **kemampuan sistem saat ini** (Tahap 3.1–3.9.3 + 4.1–4.2) terhadap kebutuhan 7 kelompok kasus khusus:

| Kelompok | Deskripsi | Status Kompatibilitas | Catatan |
|----------|-----------|----------------------|---------|
| **1. UNU-30** | Gejala tidak terhubung ke kategori driver/software | **PARTIAL** | Sistem hanya mengenali 4 kategori: `driver_software`, `overheating`, `storage_disk`, `ram_memory`. Gejala tanpa kategori tidak dapat dipetakan. |
| **2. UNU-46–48** | Red herring & UCS early stopping | **PARTIAL** | UCS memiliki `is_goal_state()` yang berhenti saat kategori terkonfirmasi. Red herring (bukti misleading) ditangani via `misleading_support` tapi tidak ada validasi skenario khusus. |
| **3. UNU-25 & UNU-49** | Bukti pemeriksaan bertentangan | **PASS** | Sistem menangani `contradicting_evidence` dan `conflicting_categories`. `is_category_conflicting()` mendeteksi bukti yang mendukung sekaligus menolak. |
| **4. UNU-42–45** | Skenario kerusakan ganda | **PARTIAL** | UCS menangani multiple kategori via `possible_categories` (frozenset). Tapi tidak ada validasi skenario multi-root-cause spesifik. |
| **5. UNU-12–20** | Kasus di luar cakupan | **PARTIAL** | `knowledge_status = UNKNOWN` ditangani via `OfflineGuidance`. Tapi tidak ada penanganan khusus per skenario UNU. |
| **5. UNU-26,27,31–35** | Tanpa kerusakan/akar tersembunyi | **PARTIAL** | `knowledge_status = UNKNOWN` + `OfflineGuidance`. Tidak ada penanganan khusus "tanpa kerusakan". |
| **7. UNU-51–52** | Kasus di luar cakupan lainnya | **PARTIAL** | Sama seperti UNU-12–20. |

---

## 5. AUDIT KOMPATIBILITAS OUTCOME

### Outcome Values di Sistem Diagnosis

| Outcome Constant | Nilai String | Sumber |
|-----------------|--------------|--------|
| `CORRECT_CONCLUSIVE` | `"correct_conclusive"` | `evaluation/run_evaluation.py` |
| `INCORRECT_CONCLUSIVE` | `"incorrect_conclusive"` | `evaluation/run_evaluation.py` |
| `CORRECT_INCONCLUSIVE` | `"correct_inconclusive"` | `evaluation/run_evaluation.py` |
| `MISSED_CONCLUSIVE` | `"missed_conclusive"` | `evaluation/run_evaluation.py` |
| `FALSE_POSITIVE` | `"false_positive"` | `evaluation/run_evaluation.py` |
| `OBSERVATION_LIMITED_CONCLUSIVE` | `"observation_limited_conclusive"` | `evaluation/run_evaluation.py` |

**Outcome di Checklist (`evaluation/checklist.py`):**
| Outcome | Deskripsi |
|---------|-----------|
| `correct` | Diagnosis benar |
| `wrong_diagnosis` | Diagnosis salah |
| `correct_inconclusive` | Inkonklusif yang benar |
| `false_negative` | False negative (seharusnya konklusif tapi inconclusive) |
| `false_positive` | False positive (bukti teramati tapi salah) |

### Outcome Values di Diagnostic Tests (`data/diagnostic_tests.json`)

| Test ID | Possible Outcomes | Outcome Types |
|---------|-------------------|---------------|
| `test_cpu_gpu_temp` | `normal`, `elevated`, `critical`, `inconclusive`, `false_positive`, `false_negative` | `normal`/`abnormal`/`uncertain`/`misleading` |
| `test_smart_disk` | `healthy`, `warning`, `bad`, `inconclusive`, `false_positive`, `false_negative` | `normal`/`abnormal`/`uncertain`/`misleading` |
| `test_driver_status` | `all_ok`, `yellow_bang`, `error_code`, `inconclusive`, `false_positive`, `false_negative` | `normal`/`abnormal`/`uncertain`/`misleading` |
| `test_disk_system_error_logs` | `no_errors`, `disk_errors_present`, `inconclusive` | `normal`/`abnormal`/`uncertain` |
| `test_error_code_history` | `no_driver_errors`, `driver_errors_found`, `inconclusive`, `false_positive`, `false_negative` | `normal`/`abnormal`/`uncertain`/`misleading` |
| `test_memory_diagnostic` | `no_errors`, `errors_found`, `inconclusive`, `false_positive`, `false_negative` | `normal`/`abnormal`/`uncertain`/`misleading` |
| `test_ram_usage_snapshot` | `normal`, `high_usage`, `inconclusive`, `false_positive`, `false_negative` | `normal`/`abnormal`/`uncertain`/`misleading` |

### Outcome Types Mapping
| Outcome Type | Nilai Outcome |
|--------------|---------------|
| `normal` | `normal`, `healthy`, `all_ok`, `no_errors`, `no_driver_errors` |
| `abnormal` | `elevated`, `critical`, `bad`, `yellow_bang`, `error_code`, `driver_errors_found`, `errors_found`, `high_usage`, `disk_errors_present` |
| `uncertain` | `inconclusive` |
| `misleading` | `false_positive`, `false_negative` |

### Kompatibilitas Outcome Skema

| Outcome dari Skema 52 Skenario | Status di Sistem | Catatan |
|------------------------------|------------------|---------|
| `false_negative` | ✅ **TERSEDIA** | `false_negative` di outcome types & checklist |
| `false_positive` | ✅ **TERSEDIA** | `false_positive` di outcome types & checklist |
| `inconclusive` | ✅ **TERSEDIA** | `inconclusive` di possible_outcomes & outcome_types |
| `normal` | ✅ **TERSEDIA** | `normal` di outcome_types |
| `abnormal` | ✅ **TERSEDIA** | `abnormal` di outcome_types |
| `misleading` | ✅ **TERSEDIA** | `misleading` di outcome_types |
| `uncertain` | ✅ **TERSEDIA** | `uncertain` di outcome_types |
| `healthy` | ⚠️ **PARTIAL** | `healthy` di `test_smart_disk` tapi tidak di test lain |
| `errors_found` | ⚠️ **PARTIAL** | Hanya di `test_memory_diagnostic` |
| `disk_errors_present` | ⚠️ **PARTIAL** | Hanya di `test_disk_system_error_logs` |
| `driver_errors_found` | ⚠️ **PARTIAL** | Hanya di `test_error_code_history` |
| `errors_found` | ⚠️ **PARTIAL** | Hanya di `test_memory_diagnostic` |
| `healthy` | ⚠️ **PARTIAL** | Hanya di `test_smart_disk` |
| `errors_found` | ⚠️ **PARTIAL** | Hanya di `test_memory_diagnostic` |
| `errors_found` | ⚠️ **PARTIAL** | Hanya di `test_memory_diagnostic` |

---

## 6. AUDIT ARSITEKTUR EVALUASI

### Struktur Evaluasi Saat Ini

| Komponen | File | Status |
|----------|------|--------|
| Dataset Baseline | `evaluation/evaluation_dataset.json` | ✅ 20 kasus |
| Dataset Extended | `data/extended_dataset.json` | ✅ 180 kasus |
| Runner Baseline/Extended | `evaluation/run_evaluation_all.py` | ✅ |
| Runner Evaluasi Tunggal | `evaluation/run_evaluation.py` | ✅ |
| Fixed-Order Checklist | `evaluation/checklist.py` | ✅ |
| Validasi Dataset | `evaluation/validate_dataset.py` | ✅ |
| Internal Benchmark UCS | `evaluation/internal_benchmark.py` | ✅ (Tahap 4.1) |
| Hasil Evaluasi | `evaluation/results/` | ✅ |

### Rekomendasi Struktur Baru untuk 52 Skenario

```
evaluation/
├── skenario_tak_lazim.json          # BARU: 52 skenario UNU
├── jalankan_skenario.py             # BARU: Runner khusus skenario
├── test_unusual_scenarios.py        # BARU: Test khusus
├── hasil_skenario.csv               # BARU: Output hasil
└── results/skenario/                # BARU: Direktori hasil
```

### Integrasi dengan Evaluasi Existing

| Opsi | Deskripsi | Rekomendasi |
|------|-----------|-------------|
| **Opsi 1: Terpisah** | File & runner terpisah (`skenario_*`) | ✅ **Direkomendasikan** - Isolasi, maintenance mudah |
| **Opsi 2: Terintegrasi** | Gabung ke `evaluation_dataset.json` | ❌ Tidak disarankan - kompleksitas tinggi |
| **Opsi 3: Hybrid** | File terpisah tapi runner terintegrasi di `run_evaluation_all.py` | ✅ Alternatif |

**Rekomendasi:** **Opsi 1 (Terpisah)** - Memisahkan skenario tak lazim dari evaluasi baseline/extended memudahkan maintenance, versioning, dan debugging.

---

## 7. RISIKO TERHADAP UCS DAN MESIN DIAGNOSIS

| Risiko | Severity | Deskripsi | Mitigasi |
|--------|----------|-----------|----------|
| **Kategori tidak dikenal** | HIGH | Gejala tanpa kategori di `related_categories` → UNKNOWN | Tambah validasi kategori di `create_user_defined_symptom()` |
| **Red herring / Early stopping** | MEDIUM | `misleading_support` bisa trigger early stopping | Validasi UCS early stopping di `is_goal_state()` |
| **Bukti bertentangan** | LOW | Sudah ditangani via `contradicting_evidence` & `conflicting_categories` | Monitoring log |
| **Kerusakan ganda** | MEDIUM | Multiple `possible_categories` tapi tidak ada validasi multi-root | Tambah validasi multi-root-cause |
| **Di luar cakupan** | MEDIUM | `UNKNOWN` → `OfflineGuidance` generic | Tambah handler khusus per UNU |
| **Tanpa kerusakan** | MEDIUM | `UNKNOWN` + `OfflineGuidance` | Handler khusus "no_fault" |
| **Outcome tidak dikenal** | LOW | Outcome skenario tidak semua termapping | Mapping tabel outcome wajib |

---

## 8. RISIKO TERHADAP EVALUASI BASELINE/EXTENDED DAN TAHAP 4

| Risiko | Dampak | Mitigasi |
|--------|--------|----------|
| **Dataset kontaminasi** | LOW | File skenario terpisah (`skenario_tak_lazim.json`) |
| **Runner konflik** | LOW | Runner terpisah (`jalankan_skenario.py`) |
| **Hasil evaluasi tercampur** | LOW | Output directory terpisah: `evaluation/results/skenario/` |
| **Regression test** | LOW | Test baru di `tests/test_unusual_scenarios.py` |

---

## 9. DAFTAR FILE YANG NANTINYA PERLU DIBUAT/DIPERBARUI

| File | Status | Prioritas | Deskripsi |
|------|--------|-----------|-----------|
| `evaluation/skenario_tak_lazim.json` | **BARU** | **CRITICAL** | 52 skenario UNU dengan schema lengkap |
| `evaluation/jalankan_skenario.py` | **BARU** | **CRITICAL** | Runner untuk eksekusi 52 skenario |
| `evaluation/hasil_skenario.csv` | **BARU** | **HIGH** | Output hasil evaluasi CSV |
| `tests/test_unusual_scenarios.py` | **BARU** | **HIGH** | Unit test untuk 52 skenario |
| `evaluation/run_evaluation_all.py` | **UPDATE** | **MEDIUM** | Tambah mode `--mode skenario` |
| `evaluation/run_evaluation.py` | **UPDATE** | **MEDIUM** | Handle skenario UNU khusus |
| `evaluation/validate_dataset.py` | **UPDATE** | **MEDIUM** | Validasi schema skenario |
| `DOKUMENTASI_TEKNIS_FINAL.md` | **UPDATE** | **MEDIUM** | Tambah dokumentasi skenario |
| `PANDUAN_PENELUSURAN_HASIL.md` | **UPDATE** | **LOW** | Panduan interpretasi hasil |
| `README.md` | **UPDATE** | **LOW** | Instruksi menjalankan skenario |

---

## 10. REKOMENDASI URUTAN IMPLEMENTASI TAHAP 5.2+

### Urutan Implementasi (Prioritas)

| Urutan | Task | Estimasi | Dependency |
|--------|------|----------|------------|
| **1** | Buat `skenario_tak_lazim.json` (schema + 52 kasus) | 2 hari | - |
| **2** | Buat `jalankan_skenario.py` (runner) | 1 hari | #1 |
| **3** | Buat `tests/test_unusual_scenarios.py` | 1 hari | #1, #2 |
| **4** | Update `run_evaluation_all.py` (mode skenario) | 0.5 hari | #2 |
| **5** | Buat `evaluation/validate_dataset.py` untuk skenario | 0.5 hari | #1 |
| **6** | Buat `evaluation/hasil_skenario.csv` output | 0.5 hari | #2 |
| **7** | Update `run_evaluation_all.py` (mode skenario) | 0.5 hari | #4 |
| **8** | Update dokumentasi (`DOKUMENTASI_TEKNIS_FINAL.md`) | 0.5 hari | #1-#7 |
| **7** | Update `README.md` & `PANDUAN_PENELUSURAN_HASIL.md` | 0.5 hari | #1-#7 |
| **8** | Integration test full pipeline | 1 hari | #1-#7 |

**Total Estimasi:** ~8 hari kerja

---

## KESIMPULAN AUDIT

### Status Keseluruhan: **NOT AVAILABLE** (Aset belum ada)

| Kategori | Status |
|----------|--------|
| Aset skenario | ❌ **NOT AVAILABLE** |
| Runner skenario | ❌ **NOT AVAILABLE** |
| Test skenario | ❌ **NOT AVAILABLE** |
| Output CSV | ❌ **NOT AVAILABLE** |
| Dokumentasi | ❌ **BELUM ADA** |

### Kompatibilitas Sistem Saat Ini
| Aspek | Status | Catatan |
|-------|--------|---------|
| Outcome mapping | ⚠️ **PARTIAL** | Beberapa outcome skenario belum termapping |
| Outcome types | ⚠️ **PARTIAL** | Beberapa outcome type spesifik test tidak lengkap |
| Arsitektur evaluasi | ✅ **SIAP** | Arsitek modular, siap extend |
| UCS & Diagnosis | ✅ **KOMPATIBEL** | Tidak perlu ubah algoritma |
| Evaluasi existing | ✅ **TIDAK TERGANGGU** | Struktur modular |

### Rekomendasi Utama
1. **Prioritas Utama:** Buat `skenario_tak_lazim.json` dengan 52 kasus UNU lengkap
2. **Runner Terpisah:** Buat `jalankan_skenario.py` terpisah dari evaluasi baseline/extended
3. **Test Coverage:** Buat `tests/test_unusual_scenarios.py` dengan coverage 52 skenario
4. **Dokumentasi:** Update `DOKUMENTASI_TEKNIS_FINAL.md` dan `README.md`

---

**Status Audit:** **NOT AVAILABLE** - Aset 52 skenario belum tersedia, perlu implementasi penuh Tahap 5.2+

**Rekomendasi:** Mulai implementasi Tahap 5.2 dengan membuat `skenario_tak_lazim.json` sebagai fondasi.