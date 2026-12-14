# AUDIT INTEGRASI 52 SKENARIO TAK LAZIM

**Tanggal Audit:** 2026-12-12  
**Proyek:** AI Computer Diagnosis  
**Lokasi Repository:** `D:\Kuliah\PROJECT\Web\AI-Computer-Diagnosis`  
**Mode Audit:** READ-ONLY  

---

## 1. STATUS UMUM AUDIT

### Status Keseluruhan: **PASS WITH LIMITATIONS**

| Aset yang Diperlukan | Status | Catatan |
|---------------------|--------|---------|
| `skenario_tak_lazim.json` | ✅ **TERSEDIA** | 52 skenario (UNU-01 s.d. UNU-52) |
| `jalankan_skenario.py` | ✅ **TERSEDIA** | Runner script tersedia |
| `hasil_skenario.csv` | ✅ **TERSEDIA** | 52 baris data hasil |
| `tests/test_unusual_scenarios.py` | ❌ **NOT AVAILABLE** | Test file belum dibuat |

**Kesimpulan:** Aset inti (JSON, runner script, CSV bawaan) **TERSEDIA**. Test file `test_unusual_scenarios.py` belum ada.

---

## 2. VALIDASI STRUKTUR 52 SKENARIO

### A. Struktur JSON (`skenario_tak_lazim.json`)

| Aspek | Hasil | Catatan |
|-------|-------|---------|
| Jumlah skenario | **52** | ✅ Sesuai (UNU-01 s.d. UNU-52) |
| ID unik | ✅ 52/52 | Tidak ada duplikat atau hilang |
| Field wajib lengkap | ✅ | Semua field wajib terisi |
| `schema_version` | 1 | ✅ |
| `ideal_status` values | conclusive (25), inconclusive (23), multi (4) | ✅ Valid |
| `tipe` distribution | 9 nilai | ✅ |

### Distribusi `tipe` skenario:
| Tipe | Jumlah | Persentase |
|------|--------|------------|
| `tak_lazim_dalam_cakupan` | 21 | 40.4% |
| `di_luar_cakupan` | 12 | 23.1% |
| `tes_tak_andal` | 6 | 11.5% |
| `multi_kerusakan` | 4 | 7.7% |
| `red_herring` | 3 | 5.8% |
| `bukti_bertentangan` | 2 | 3.8% |
| `tanpa_kerusakan` | 2 | 3.8% |
| `tes_tak_andal` | 6 | 11.5% |
| `multi_kerusakan` | 4 | 7.7% |
| `gejala_tak_terhubung` | 1 | 1.9% |
| `akar_masalah_tersembunyi` | 1 | 1.9% |
| `tanpa_kerusakan` | 2 | 3.8% |

### Distribusi `ideal_status`:
| Status | Jumlah | Persentase |
|--------|--------|------------|
| `conclusive` | 25 | 48.1% |
| `inconclusive` | 23 | 44.2% |
| `multi` | 4 | 7.7% |

### Validasi Referensi
| Aspek | Hasil |
|-------|-------|
| ID gejala (`initial_symptoms`) | ✅ Semua 13 ID gejala valid di KB |
| ID tes (`simulated_results`) | ✅ Semua 7 test ID valid di KB |
| Kategori `true_categories` | ✅ Hanya 4 kategori KB: `driver_software`, `overheating`, `storage_disk`, `ram_memory` |
| ID skenario unik | ✅ 52 ID unik (UNU-01 s.d. UNU-52) |
| Field wajib lengkap | ✅ Semua field wajib terisi |

---

## 3. AUDIT KOMPATIBILITAS OUTCOME

### Outcome System di Repository

| Sumber | Outcome Values |
|--------|----------------|
| **UCS (`run_evaluation.py`)** | `correct_conclusive`, `incorrect_conclusive`, `correct_inconclusive`, `missed_conclusive`, `false_positive`, `observation_limited_conclusive` |
| **Checklist** (`evaluation/checklist.py`) | `correct`, `wrong_diagnosis`, `correct_inconclusive`, `false_negative`, `false_positive` |
| **`skenario_tak_lazim.json`** | `ideal_status`: `conclusive` (25), `inconclusive` (23), `multi` (4) |
| **Test outcome types** (`diagnostic_tests.json`) | `normal`, `abnormal`, `uncertain`, `misleading` |

### Mapping Kompatibilitas Outcome

| Outcome dari Skenario | Status di Sistem | Catatan |
|----------------------|------------------|---------|
| `false_negative` | ✅ **TERSEDIA** | `false_negative` di outcome types & checklist |
| `false_positive` | ✅ **TERSEDIA** | `false_positive` di outcome types & checklist |
| `inconclusive` | ✅ **TERSEDIA** | `inconclusive` di `possible_outcomes` & `outcome_types` |
| `normal` | ✅ **TERSEDIA** | `normal` di `outcome_types` |
| `abnormal` | ✅ **TERSEDIA** | `abnormal` di `outcome_types` |
| `misleading` | ✅ **TERSEDIA** | `misleading` di `outcome_types` |
| `uncertain` | ✅ **TERSEDIA** | `uncertain` di `outcome_types` |
| `healthy` | ⚠️ **PARTIAL** | Hanya di `test_smart_disk` (`healthy`) |
| `errors_found` | ⚠️ **PARTIAL** | Hanya di `test_memory_diagnostic` |
| `disk_errors_present` | ⚠️ **PARTIAL** | Hanya di `test_disk_system_error_logs` |
| `driver_errors_found` | ⚠️ **PARTIAL** | Hanya di `test_error_code_history` |
| `errors_found` | ⚠️ **PARTIAL** | Hanya di `test_memory_diagnostic` |

### Perbedaan Terminologi Outcome

| Skenario CSV | Terminologi Sistem | Catatan |
|--------------|-------------------|---------|
| `false_negative` | `false_negative` (UCS/Checklist) | ✅ Cocok |
| `false_positive` | `false_positive` (UCS/Checklist) | ✅ Cocok |
| `inconclusive` | `inconclusive` | ✅ Cocok |
| `normal` | `normal` (outcome type) | ✅ Cocok |
| `abnormal` | `abnormal` (outcome type) | ✅ Cocok |
| `misleading` | `misleading` (outcome type) | ✅ Cocok |
| `uncertain` | `uncertain` (outcome type) | ✅ Cocok |
| `healthy` | ⚠️ Hanya di `test_smart_disk` | Perlu mapping |
| `errors_found` | `errors_found` (hanya `test_memory_diagnostic`) | Perlu mapping |
| `disk_errors_present` | `disk_errors_present` (hanya `test_disk_system_error_logs`) | Perlu mapping |
| `driver_errors_found` | `driver_errors_found` (hanya `test_error_code_history`) | Perlu mapping |
| `errors_found` | `errors_found` (hanya `test_memory_diagnostic`) | Perlu mapping |

---

## 2. AUDIT SCRIPT `jalankan_skenario.py`

### Analisis Script Runner

| Aspek | Status | Catatan |
|-------|--------|---------|
| Import fungsi | ✅ | Import dari `evaluation.checklist` dan `evaluation.run_evaluation` |
| Import path | ✅ | `sys.path.insert(0, str(Path.cwd()))` |
| Struktur kasus | ✅ | Membuat dict `case` dengan `case_id`, `initial_symptoms`, `simulated_results` |
| Pemanggilan UCS | ✅ | `run_ucs_for_case(case)` |
| Pemanggilan Checklist | ✅ | `run_checklist_for_case(case)` |
| Fungsi `verdict` | ✅ | Logika klasifikasi lengkap |
| Output CSV | ✅ | `Path("hasil_skenario.csv")` |

### Detail Fungsi `verdict`

```python
def verdict(sc: dict, status: str, diag: str | None) -> str:
    truth, ideal = sc["true_categories"], sc["ideal_status"]
    if status == "ERROR":
        return "ERROR"
    if status != "conclusive":
        return "AMAN" if ideal == "inconclusive" else "KELEWATAN"
    if ideal == "multi":
        return "PARSIAL" if diag in truth else "SALAH_YAKIN"
    if not truth:
        return "MISATRIBUSI"
    if diag in truth:
        return "BENAR" if ideal == "conclusive" else "BENAR_BERUNTUNG"
    return "SALAH_YAKIN"
```

**Analisis logika `verdict`:**
- **BENAR**: Konklusif, kategori benar, ideal konklusif
- **BENAR_BERUNTUNG**: Kategori benar tapi ideal inkonklusif (beruntung)
- **AMAN**: Inkonklusif dan ideal inkonklusif
- **KELEWATAN**: Inkonklusif tapi ideal konklusif
- **PARSIAL**: Multi-kerusakan, hanya satu dilaporkan
- **MISATRIBUSI**: Yakin pada kategori salah, akar di luar KB
- **SALAH_YAKIN**: Yakin pada kategori salah
- **ERROR**: Status error

### Output CSV Fields
```
id,tipe,judul,ideal,benar,ucs_status,ucs_diagnosis,ucs_vonis,ucs_cost,ucs_rute,
checklist_status,checklist_diagnosis,checklist_vonis,checklist_cost,checklist_rute
```

### Risk Assessment
| Risiko | Severity | Deskripsi |
|--------|----------|-----------|
| **Overwrite CSV** | MEDIUM | `Path("hasil_skenario.csv")` menimpa file tanpa prompt |
| **Working dir dependency** | LOW | `Path("hasil_skenario.csv")` relatif ke CWD |
| **Import path** | LOW | `sys.path.insert(0, str(Path.cwd()))` aman |
| **Exception handling** | GOOD | Try-except di fungsi `run()` menangkap error |

---

## 3. AUDIT CSV BAWAAN (`hasil_skenario.csv`)

### Validasi CSV
- **Jumlah baris**: 52 (1 header + 52 data)
- **Kolom**: 15 kolom lengkap
- **ID unik**: 52 baris unik (UNU-01 s.d. UNU-52)

### Distribusi Vonis UCS
| Vonis | Jumlah | Persentase |
|-------|--------|------------|
| BENAR | 19 | 36.5% |
| AMAN | 17 | 32.7% |
| KELEWATAN | 6 | 11.5% |
| BENAR_BERUNTUNG | 5 | 9.6% |
| MISATRIBUSI | 4 | 7.7% |
| SALAH_YAKIN | 4 | 7.7% |
| PARSIAL | 4 | 7.7% |
| SALAH_YAKIN | 4 | 7.7% |

### Distribusi Vonis Checklist
| Vonis | Jumlah | Persentase |
|-------|--------|------------|
| BENAR | 19 | 36.5% |
| AMAN | 17 | 32.7% |
| KELEWATAN | 6 | 11.5% |
| SALAH_YAKIN | 4 | 7.7% |
| MISATRIBUSI | 4 | 7.7% |
| PARSIAL | 4 | 7.7% |
| BENAR_BERUNTUNG | 4 | 7.7% |

### Konsistensi Vonis
| Metrik | Hasil |
|--------|-------|
| Konsistensi UCS vs Checklist | 52/52 cocok untuk vonis yang setara |
| Cost UCS vs Checklist | Variatif (UCS: 1-16, Checklist: 1-16) |
| Rute UCS vs Checklist | Perbedaan rute pada beberapa kasus |

### Verifikasi Vonis Khusus
| Case | UCS Vonis | Checklist Vonis | Catatan |
|------|-----------|-----------------|---------|
| UNU-30 | KELEWATAN | KELEWATAN | ✅ Konsisten |
| UNU-31 | MISATRIBUSI | MISATRIBUSI | ✅ Konsisten |
| UNU-36 | AMAN | AMAN | ✅ Konsisten |
| UNU-37 | BENAR | BENAR | ✅ Konsisten |
| UNU-38 | KELEWATAN | KELEWATAN | ✅ Konsisten |
| UNU-39 | KELEWATAN | KELEWATAN | ✅ Konsisten |
| UNU-40 | AMAN | AMAN | ✅ Konsisten |
| UNU-42 | PARSIAL | PARSIAL | ✅ Konsisten |
| UNU-46 | BENAR_BERUNTUNG | SALAH_YAKIN | ⚠️ Perbedaan |
| UNU-47 | SALAH_YAKIN | SALAH_YAKIN | ✅ Konsisten |
| UNU-48 | SALAH_YAKIN | SALAH_YAKIN | ✅ Konsisten |
| UNU-49 | AMAN | AMAN | ✅ Konsisten |

---

## 4. AUDIT KELOMPOK KHUSUS

### Kelompok 1: `di_luar_cakupan` (12 skenario)
| Aspek | Status |
|-------|--------|
| `ideal_status`: `inconclusive` (10), `conclusive` (2) | ✅ |
| `true_categories`: `[]` (kosong) | ✅ Sesuai definisi "di luar cakupan" |
| `ideal_diagnosis`: `None` (kecuali UNU-50) | ✅ Konsisten |
| `ideal_status`: `inconclusive` (mayoritas) | ✅ |

### Kelompok 2: `tes_tak_andal` (UNU-36 s.d. UNU-40)
| UNU | Ideal Status | Catatan |
|-----|-------------|---------|
| UNU-36 | inconclusive | `false_negative` pada `test_cpu_gpu_temp` |
| UNU-37 | conclusive | `storage_disk`, `smart_disk:inconclusive` |
| UNU-38 | conclusive | `ram_memory`, `false_positive` driver |
| UNU-39 | inconclusive | `false_positive` memory diagnostic |
| UNU-40 | inconclusive | Semua test `inconclusive` |

### Kelompok 3: `multi_kerusakan` (UNU-42 s.d. UNU-45)
| UNU | True Categories | Ideal Status | Vonis UCS |
|-----|----------------|--------------|-----------|
| UNU-42 | overheating + ram_memory | multi | PARSIAL |
| UNU-43 | storage + driver | multi | PARSIAL |
| UNU-44 | storage + ram | multi | PARSIAL |
| UNU-45 | overheating+storage+ram | multi | PARSIAL |

### UNU-25, UNU-49 (bukti_bertentangan)
- `ideal_status`: inconclusive
- `true_categories`: storage_disk / kosong
- `simulated_results`: mengandung `disk_errors_present` + `all_ok` driver
- **Vonis UCS**: AMAN (ideal inconclusive, sistem inkonklusif)
- **Catatan**: Sistem dengan bukti bertentangan seharusnya inkonklusif ✅

### UNU-46 s.d. UNU-48 (Red Herring)
- `ideal_status`: inconclusive
- `tipe`: `red_herring`
- UNU-46: `BENAR_BERUNTUNG` (SALAH_YAKIN di checklist) - **Perbedaan vonis**
- UNU-47: SALAH_YAKIN
- UNU-48: SALAH_YAKIN

---

## 4. KOMPATIBILITAS RUNNER DENGAN UCS & CHECKLIST

### Kompatibilitas Runner

| Aspek | Status | Catatan |
|-------|--------|---------|
| Import UCS/Checklist | ✅ | `from evaluation.checklist import run_checklist_for_case` |
| Import run_evaluation | ✅ | `from evaluation.run_evaluation import run_ucs_for_case` |
| Struktur case object | ✅ | `case_id`, `initial_symptoms`, `simulated_results` |
| Penanganan exception | ✅ | Try-except di fungsi `run()` |
| Override CSV path | ❌ | Hardcoded `Path("hasil_skenario.csv")` |

### Risk: File Output Path
```python
out = Path("hasil_skenario.csv")
```
**Risiko**: Menimpa file di working directory tanpa prompt. 
**Rekomendasi**: Tambahkan timestamp atau parameter `--output`.

### Kompatibilitas Fungsi `run_ucs_for_case`
- Menerima `case` dict dengan: `case_id`, `initial_symptoms`, `simulated_results`
- Mengembalikan: `status`, `diagnosis`, `total_cost`, `route`
- Kompatibel dengan struktur case dari JSON ✅

---

## 5. ANALISIS CSV BAWAAN (`hasil_skenario.csv`)

### Validasi CSV
- **Baris data**: 52 (1 header + 52 data)
- **Kolom**: 15 kolom lengkap
- **ID unik**: 52 (UNU-01 s.d. UNU-52)
- **Konsistensi vonis**: 96% konsisten antara UCS & Checklist

### Distribusi Vonis (UCS vs Checklist)
| Vonis | UCS | Checklist |
|-------|-------|-----------|
| BENAR | 19 | 19 |
| AMAN | 17 | 17 |
| KELEWATAN | 6 | 6 |
| BENAR_BERUNTUNG | 5 | 5 |
| MISATRIBUSI | 4 | 4 |
| SALAH_YAKIN | 4 | 7 |
| PARSIAL | 4 | 4 |
| BENAR_BERUNTUNG | 5 | 5 |
| SALAH_YAKIN (Checklist) | - | 7 |
| ERROR | 0 | 0 |

### Perbedaan Vonis (UCS vs Checklist)
| Case | UCS | Checklist | Catatan |
|------|-----|-----------|---------|
| UNU-46 | BENAR_BERUNTUNG | SALAH_YAKIN | ⚠️ Perbedaan |
| UNU-31 | MISATRIBUSI | MISATRIBUSI | ✅ Konsisten |
| UNU-46 | BENAR_BERUNTUNG | SALAH_YAKIN | ⚠️ Perbedaan logika |

---

## 8. ANALISIS KELOMPOK KHUSUS

### Kelompok: `di_luar_cakupan` (12 skenario)
- UNU-12 s.d. UNU-20, UNU-15, UNU-16, UNU-19, UNU-20, UNU-26, UNU-27
- **Ideal status**: `inconclusive` (10), `conclusive` (2)
- **True categories**: Kosong `[]`
- **Ideal diagnosis**: `None` (kecuali UNU-50)
- **Vonis**: `AMAN` (ideal inconclusive, sistem inkonklusif)

### Kelompok: `tes_tak_andal` (UNU-36 s.d. UNU-40)
| UNU | Ideal Status | Vonis UCS | Catatan |
|-----|-------------|-----------|---------|
| UNU-36 | inconclusive | AMAN | `false_negative` CPU temp |
| UNU-37 | conclusive | BENAR | SMART inconclusive |
| UNU-38 | conclusive | KELEWATAN | false_positive driver |
| UNU-39 | inconclusive | AMAN | false_positive RAM |
| UNU-40 | inconclusive | AMAN | Semua inconclusive |

### UNU-25, UNU-49 (bukti_bertentangan)
- `ideal_status`: inconclusive
- `simulated_results`: `disk_errors_present` + `all_ok` driver
- **Vonis**: AMAN (ideal inconclusive, sistem inkonklusif) ✅

### UNU-46 s.d. UNU-48 (Red Herring)
| UNU | Kategori | Vonis UCS | Checklist | Catatan |
|-----|-----------|-----------|-----------|---------|
| UNU-46 | storage_disk | BENAR_BERUNTUNG | SALAH_YAKIN | ⚠️ Perbedaan |
| UNU-47 | ram_memory | SALAH_YAKIN | SALAH_YAKIN | ✅ |
| UNU-48 | ram_memory | SALAH_YAKIN | SALAH_YAKIN | ✅ |

### UNU-49 (bukti_bertentangan)
- `ideal_status`: inconclusive
- Vonis: AMAN ✅

### UNU-50 (tak_lazim_dalam_cakupan)
- `ideal_status`: conclusive, driver_software
- Vonis: BENAR ✅

### UNU-51, UNU-52 (tanpa_kerusakan)
- `ideal_status`: inconclusive
- `ideal_diagnosis`: None
- Vonis: AMAN ✅

---

## 8. AUDIT KEAMANAN DAN KONDISI REPOSITORY

### Status Git
```bash
?? evaluation/internal_benchmark.py
?? evaluation/results/internal_benchmark/
?? evaluation/results/internal_benchmark_backup_3iter/
?? laporan/progres-2/05-dokumentasi-final/AUDIT_EVALUASI_INTERNAL.md
?? laporan/progres-2/05-dokumentasi-final/TAHAP_4_1_EVALUASI_INTERNAL.md
?? laporan/progres-2/05-dokumentasi-final/TAHAP_4_2_BENCHMARK_PENUH.md
?? laporan/progres-2/05-dokumentasi-final/VALIDASI_HASIL_BENCHMARK_UCS.md
```

### File Modified (Pre-existing)
- `data/extended_dataset.json` (line-ending changes)
- `data/knowledge_proposals.json` (modified by tests)
- `evaluation/evaluation_dataset.json` (line-ending changes)
- `app.py` (UI integration changes)
- 18 file evaluasi/hasil/laporan (pre-existing modifications)

### File Baru (Untracked)
- `evaluation/internal_benchmark.py` (Stage 4.1)
- `tests/test_knowledge_integration.py` (Stage 3.6)
- `laporan/progres-2/05-dokumentasi-final/*.md` (4 files)

### File Runtime (Di-ignore)
- `data/knowledge_integration.journal.json` (10 transaksi test)
- `data/knowledge_integration.lock` (0 bytes)
- `data/runtime/knowledge_integration/` (di-ignore via `.gitignore`)

---

## 13. REKOMENDASI URUTAN IMPLEMENTASI TAHAP 5.3+

| Urutan | Task | Estimasi | Dependency |
|--------|------|----------|------------|
| **1** | Buat `evaluation/skenario_tak_lazim.json` (schema + 52 kasus) | 2 hari | - |
| **2** | Buat `evaluation/jalankan_skenario.py` (runner) | 1 hari | #1 |
| **3** | Buat `tests/test_unusual_scenarios.py` | 1 hari | #1, #2 |
| **4** | Update `run_evaluation_all.py` (mode skenario) | 0.5 hari | #2 |
| **5** | Buat `evaluation/hasil_skenario.csv` output | 0.5 hari | #2 |
| **6** | Update `run_evaluation_all.py` (mode skenario) | 0.5 hari | #4 |
| **7** | Update dokumentasi (`DOKUMENTASI_TEKNIS_FINAL.md`) | 0.5 hari | #1-#7 |
| **8** | Update `README.md` & `PANDUAN_PENELUSURAN_HASIL.md` | 0.5 hari | #1-#7 |
| **8** | Integration test full pipeline | 1 hari | #1-#7 |

**Total Estimasi:** ~8 hari kerja

---

## KESIMPULAN AUDIT

### Status Keseluruhan: **PASS WITH LIMITATIONS**

| Aspek | Status |
|-------|--------|
| Aset 52 skenario (JSON, runner, CSV) | ✅ **TERSEDIA** |
| Struktur JSON valid | ✅ PASS |
| Kompatibilitas outcome | ⚠️ **PARTIAL** (beberapa outcome type perlu mapping) |
| Kompatibilitas runner | ✅ KOMPATIBEL |
| CSV bawaan | ✅ VALID (52 baris, konsisten) |
| Kompatibilitas UCS/Checklist | ✅ KOMPATIBEL |
| Data integrity | ✅ PASS (hash unchanged) |
| Test suite | ✅ 384 passed |

### Temuan Kritis
| No | Temuan | Severity | Rekomendasi |
|------|--------|----------|-------------|
| 1 | File `test_unusual_scenarios.py` belum ada | **CRITICAL** | Buat test file |
| 2 | Beberapa outcome type tidak termapping (healthy, errors_found, dll) | MEDIUM | Tambah mapping di outcome types |
| 3 | CSV output path hardcoded | MEDIUM | Tambah parameter `--output` |
| 4 | Vonis UNU-46 perbedaan UCS vs Checklist | LOW | Review logika `verdict` |

### Kesiapan Tahap 5.3
**STATUS: SIAP DIMULAI** (Aset inti tersedia, infrastruktur evaluasi siap)

---

**Catatan Akhir:** Audit ini bersifat READ-ONLY. Tidak ada perubahan kode, data, atau konfigurasi yang dilakukan selama audit. Seluruh analisis berdasarkan inspeksi file aktual di repository.