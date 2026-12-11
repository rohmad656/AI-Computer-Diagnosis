# AUDIT PERSIAPAN EVALUASI INTERNAL ALGORITMA UCS

**Tanggal Audit:** 2026-12-11  
**Proyek:** AI Computer Diagnosis  
**Lokasi:** `D:\Kuliah\PROJECT\Web\AI-Computer-Diagnosis`  
**Mode Audit:** READ-ONLY (Tidak ada perubahan kode/data)  

---

## 1. RINGKASAN KONDISI EVALUASI SAAT INI

### Status Keseluruhan
**EVALUASI INTERNAL ALGORITMA UCS: BELUM TERSEDIA**

Sistem evaluasi saat ini **tidak memiliki mekanisme pengukuran waktu eksekusi UCS** yang dibutuhkan untuk evaluasi internal (mean, median, mode, standar deviasi waktu eksekusi dengan 20 pengulangan per kasus). Evaluasi yang ada fokus pada perbandingan akurasi (accuracy), cost (biaya relatif UCS), dan jumlah tes, bukan waktu eksekusi nyata.

---

## 2. FILE DAN FUNGSI YANG TERKAIT

### File Evaluasi Utama

| File | Fungsi Utama |
|------|--------------|
| `evaluation/run_evaluation.py` | Menjalankan evaluasi UCS vs Fixed-Order Checklist pada dataset evaluasi |
| `evaluation/checklist.py` | Implementasi Fixed-Order Checklist untuk perbandingan |
| `evaluation/run_evaluation_all.py` | Runner untuk baseline, extended, combined dataset |
| `evaluation/checklist.py` | Fixed-Order Troubleshooting Checklist |
| `evaluation/run_evaluation_all.py` | Runner untuk baseline, extended, combined |
| `evaluation/visualize.py` | Visualisasi hasil evaluasi (chart) |

### File Dataset

| File | Isi |
|------|-----|
| `evaluation/evaluation_dataset.json` | 20 kasus baseline (case_id, initial_symptoms, simulated_results, expected_diagnosis, expected_status) |
| `data/extended_dataset.json` | 180 kasus extended (id, primary_category, initial_symptoms, simulated_test_results, expected_diagnosis) |
| `data/diagnostic_tests.json` | 7 test diagnostik (cost 1-5, possible_outcomes, evidence_mapping) |

### File Inti Algoritma UCS

| File | Fungsi |
|------|--------|
| `core/ucs.py` | Implementasi UCS (uniform_cost_search, uniform_cost_search_with_limit) |
| `core/diagnosis.py` | Mesin diagnosis (initialize_diagnosis, get_next_recommended_test, evaluate_diagnosis, apply_test_result) |
| `core/knowledge_base.py` | Load KB (symptoms.json, diagnostic_tests.json) |

---

## 3. MEKANISME PENGUKURAN WAKTU UCS

### Temuan: **TIDAK ADA MENGUKUR WAKTU EKSEKUSI UCS**

**Bukti:**
- Tidak ada `import time` atau `time.perf_counter()` atau `time.perf_counter_ns()` di:
  - `evaluation/run_evaluation.py`
  - `evaluation/checklist.py`
  - `core/ucs.py`
  - `core/diagnosis.py`
  - `evaluation/run_evaluation_all.py`

- Fungsi `run_ucs_for_case()` di `run_evaluation.py` menjalankan UCS sampai selesai **tanpa pengukuran waktu**

- Fungsi `run_checklist_for_case()` di `checklist.py` juga tidak mengukur waktu

**Yang Diukur Saat Ini (BUKAN Waktu Eksekusi):**
- `total_cost` (biaya relatif UCS: cost 1-5 dari diagnostic_tests.json)
- `test_count` (jumlah pemeriksaan)
- `accuracy`, `coverage`, `false_positive_rate`, `false_negative_rate`
- `average_cost`, `average_test_count` (agregat dari cost/test_count)

**Yang TIDAK Diukur:**
- Waktu eksekusi UCS per kasus (ms/s)
- Waktu eksekusi per step/iterasi UCS
- Waktu total diagnosis end-to-end
- Variasi waktu antar pengulangan

---

## 4. MEKANISME PENGULANGAN PENGUJIAN

### Status: **TIDAK ADA MENGULANG 20x DENGAN INPUT SAMA**

| Kriteria | Status |
|----------|--------|
| 20 pengulangan per kasus | ❌ TIDAK ADA |
| Input yang sama tiap pengulangan | ❌ TIDAK ADA (dataset statis, 1x jalan) |
| Kondisi pengujian konsisten | ✅ Dataset statis, tapi 1x eksekusi |
| Pencatatan waktu tiap pengulangan | ❌ TIDAK ADA |

**Detail:**
- `run_evaluation.py` menjalankan **sekali** per kasus di dataset
- `run_evaluation_all.py` menjalankan baseline (20), extended (180), combined (200) **sekali masing-masing**
- Tidak ada loop pengulangan 20x
- Tidak ada mekanisme pengumpulan waktu tiap iterasi
- `run_checklist_all_cases()` juga hanya 1x per kasus

---

## 5. KETERSEDIAAN MEAN, MEDIAN, MODE, STANDAR DEVIASI

### Status: **TIDAK ADA UNTUK WAKTU EKSEKUSI**

| Statistik | Ketersediaan | Catatan |
|-----------|-------------|---------|
| **Mean waktu eksekusi** | ❌ TIDAK ADA | Hanya mean cost/mean test_count dari dataset |
| **Median waktu eksekusi** | ❌ TIDAK ADA | Tidak dihitung |
| **Mode waktu eksekusi** | ❌ TIDAK ADA | Tidak dihitung |
| **Standar Deviasi waktu** | ❌ TIDAK ADA | Tidak dihitung |

**Yang TERSEDIA (pada data hasil evaluasi):**
- `average_cost` (mean total_cost)
- `average_test_count` (mean test_count)
- `coverage`, `accuracy`, `false_positive_rate`, `false_negative_rate`
- `accuracy_among_evaluable_conclusive`, `overall_correct_rate`

> **Catatan:** Statistik yang tersedia adalah metrik **akurasi/biaya/performa diagnostik**, BUKAN statistik waktu eksekusi algoritma.

---

## 6. TEMUAN KEKURANGAN DAN KETIDAKSESUAIAN

| No | Temuan | Severity | Detail |
|----|--------|----------|--------|
| 1 | **Tidak ada pengukuran waktu eksekusi UCS** | **CRITICAL** | Tidak ada `time.perf_counter()` di `ucs.py`, `diagnosis.py`, `run_evaluation.py` |
| 2 | **Tidak ada pengulangan 20x** | **CRITICAL** | Evaluasi hanya 1x per kasus, tidak 20x |
| 2 | **Tidak ada pencatatan waktu per pengulangan** | **CRITICAL** | Tidak ada mekanisme pencatatan waktu per iterasi |
| 3 | **Tidak ada statistik waktu** | **CRITICAL** | Mean, median, mode, stdev waktu tidak ada |
| 4 | **Dataset statis, bukan eksekusi nyata** | **HIGH** | `simulated_results` dari dataset, bukan eksekusi UCS real-time |
| 5 | **Perbandingan UCS vs Checklist hanya metrik diagnostik** | **MEDIUM** | Membandingkan accuracy/cost/test_count, bukan waktu |
| 6 | **Tidak ada isolasi waktu UCS** | **MEDIUM** | Waktu UCS tidak terpisah dari Streamlit/load KB/overhead |

---

## 7. KESIAPAN EVALUASI INTERNAL

| Aspek | Status | Catatan |
|-------|--------|---------|
| Data evaluasi (dataset) | ✅ SIAP | 20 baseline + 180 extended cases |
| Dataset UCS (test, cost, evidence) | ✅ SIAP | 7 test diagnostik dengan cost 1-5 |
| Algoritma UCS | ✅ SIAP | `core/ucs.py`, `core/diagnosis.py` |
| Evaluasi diagnostik (accuracy/cost) | ✅ SIAP | 384 test passed |
| **Pengukuran waktu eksekusi UCS** | ❌ **BELUM ADA** | **BLOKER UTAMA** |
| **Pengulangan 20x per kasus** | ❌ **BELUM ADA** | **BLOKER UTAMA** |
| **Statistik waktu (mean/median/mode/std)** | ❌ **BELUM ADA** | **BLOKER UTAMA** |
| **Pemisahan waktu UCS vs overhead** | ❌ **BELUM ADA** | Perlu isolasi timing |

---

## 8. REKOMENDASI LANJUTAN (IMPLEMENTASI BERURUT)

### Prioritas 1: Infrastruktur Pengukuran Waktu
```python
# Tambahkan ke core/ucs.py atau core/diagnosis.py
import time

def get_next_recommended_test_with_timing(state: DiagnosisState):
    start = time.perf_counter_ns()
    result = get_next_recommended_test(state)
    elapsed_ns = time.perf_counter_ns() - start
    return result, elapsed_ns
```

### Prioritas 2: Runner Evaluasi dengan 20x Pengulangan
```python
# evaluation/internal_benchmark.py (baru)
def run_internal_benchmark(case, iterations=20):
    times = []
    for _ in range(iterations):
        state = initialize_diagnosis(case["initial_symptoms"])
        start = time.perf_counter_ns()
        while not is_goal_state(state):
            next_test = get_next_recommended_test(state)
            outcome = simulated_results[next_test["id"]]
            state = apply_test_result(state, next_test["id"], outcome)
        elapsed = time.perf_counter_ns() - start
        times.append(elapsed)
    return times  # list of 20 execution times in nanoseconds
```

### Prioritas 3: Statistik Deskriptif
```python
from statistics import mean, median, mode, stdev

def compute_time_stats(times_ns: list[int]) -> dict:
    times_ms = [t / 1_000_000 for t in times_ns]  # to milliseconds
    return {
        "mean_ms": mean(times_ms),
        "median_ms": median(times_ms),
        "mode_ms": mode(times_ms) if len(set(times_ms)) < len(times_ms) else None,
        "stdev_ms": stdev(times_ms) if len(times_ms) > 1 else 0,
        "min_ms": min(times_ms),
        "max_ms": max(times_ms),
    }
```

### Prioritas 4: Isolasi Waktu UCS
- Pisahkan waktu UCS murni dari:
  - Load KB (`load_symptoms()`, `load_diagnostic_tests()`)
  - Inisialisasi state (`initialize_diagnosis()`)
  - Overhead Streamlit/UI (jika ada)
  - Load KB hanya sekali di awal, bukan di setiap iterasi

### Prioritas 5: Laporan Hasil
- Tabel per kasus: mean, median, mode, stdev, min, max (ms)
- Visualisasi distribusi (histogram/boxplot)
- Perbandingan antar kategori kasus
- Analisis outlier

---

## KESIMPULAN

### ❌ **EVALUASI INTERNAL BELUM SIAP**

| Komponen | Status |
|----------|--------|
| Data evaluasi (dataset) | ✅ SIAP |
| Algoritma UCS | ✅ SIAP |
| Evaluasi diagnostik | ✅ SIAP |
| **Pengukuran waktu UCS** | ❌ **BELUM ADA** |
| **Pengulangan 20x** | ❌ **BELUM ADA** |
| **Statistik waktu (mean/median/mode/stdev)** | ❌ **BELUM ADA** |

### Status Keseluruhan: **BELUM SIAP**

Evaluasi internal algoritma UCS **tidak dapat dijalankan** saat ini karena infrastruktur pengukuran waktu tidak ada.

---

## REKOMENDASI

1. **SEBELUM** evaluasi internal: Implementasikan 5 prioritas di atas
2. **SETARAH** evaluasi: Jalankan benchmark 20x per 200 kasus (4000 run UCS total)
3. **SETELAH**: Analisis statistik dan buat laporan evaluasi internal

**Estimasi Waktu Implementasi:** 2-3 hari kerja untuk infrastruktur lengkap (timing, runner, statistik, isolasi, laporan).

---

**Catatan:** Audit ini READ-ONLY. Tidak ada perubahan kode, data, atau Git yang dilakukan selama audit ini.