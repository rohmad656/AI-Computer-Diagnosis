# PENILAIAN PROGRES KE-2

Dokumen ini memetakan kriteria penilaian ke bukti yang tersedia di repositori.
Disusun: 2026-12-04. Sumber bukti utama: `laporan/progres-2/` dan `evaluation/results/`.

Status: **SIAP DINILAI UNTUK KRITERIA 1 DAN 2**, dengan catatan pada bagian Kekurangan.

---

## 1. Kriteria 1 — Kode Berjalan Tanpa Error

| No | Bukti | Lokasi | Hasil | Status |
| :--- | :--- | :--- | :--- | :--- |
| 1.1 | Unit test | `01-log-eksekusi/pytest.txt` | `108 passed in 1.84s` | LULUS |
| 1.2 | Smoke test Streamlit | `01-log-eksekusi/streamlit-run.txt` | Server aktif 12 detik, tidak crash | LULUS |
| 1.3 | Validasi dataset baseline | `01-log-eksekusi/dataset-validation-baseline.txt` | 20 kasus valid, 0 error | LULUS |
| 1.4 | Validasi dataset extended | `01-log-eksekusi/dataset-validation-extended.txt` | 180 kasus valid, 0 error | LULUS |
| 1.5 | Validasi dataset combined | `01-log-eksekusi/dataset-validation-combined.txt` | 200 kasus valid, 0 error | LULUS |
| 1.6 | Riwayat error dan solusi | `01-log-eksekusi/TROUBLESHOOTING.md` | 4 isu terdokumentasi dan terselesaikan | LULUS |
| 1.7 | Lingkungan eksekusi | `01-log-eksekusi/environment.txt` | Windows 11, Python 3.14.10, Streamlit 1.67.0, Pytest 9.2.0 | LULUS |

Perintah verifikasi ulang:

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m evaluation.validate_dataset
.venv\Scripts\python.exe -m streamlit run app.py
```

Catatan: smoke test membuktikan server berhasil start, bukan pengujian interaksi UI manual.
Screenshot UI Progres ke-2 belum tersedia.

---

## 2. Kriteria 2 — Hasil Simulasi/Ujicoba Memenuhi Syarat Minimal

### 2.1 Sepuluh simulasi fungsional

Sumber: `03-hasil-simulasi/RINGKASAN_SIMULASI.md` dan 10 file `SIM-01` s.d. `SIM-10`.

| ID | Skenario | Hasil | Status |
| :--- | :--- | :--- | :--- |
| SIM-01 | Driver software normal | conclusive `driver_software`, cost 5.0 | PASS |
| SIM-02 | Overheating normal | conclusive `overheating`, cost 1.0 | PASS |
| SIM-03 | Storage disk normal | conclusive `storage_disk`, cost 5.0 | PASS |
| SIM-04 | RAM memory normal | conclusive `ram_memory`, cost 6.0 | PASS |
| SIM-05 | Ambiguous multi-kategori | in_progress, tidak dipaksakan, cost 3.0 | PASS |
| SIM-06 | Uncertain semua inconclusive | in_progress, cost 10.0 | PASS |
| SIM-07 | Misleading false negative RAM | inconclusive, cost 6.0 | PASS |
| SIM-08 | Evidence kontradiktif | inconclusive, cost 16.0 | PASS |
| SIM-09 | Tanpa evidence | in_progress, cost 10.0 | PASS |
| SIM-10 | Reset sesi lalu diagnosis ulang | conclusive `driver_software`, cost 2.0 | PASS |

Tingkat keberhasilan: **10/10 PASS (100%)**.

### 2.2 Evaluasi komparatif UCS vs Checklist

Sumber: `04-hasil-evaluasi/RINGKASAN_EVALUASI.md`, `evaluation/results/summary_metrics.csv`, dan `01-log-eksekusi/evaluation-*.txt`.

| Metrik | Baseline (20) | Extended (180) | Combined (200) |
| :--- | ---: | ---: | ---: |
| Correct conclusive | 15 | 92 | 107 |
| Incorrect conclusive | 0 | 0 | 0 |
| Correct inconclusive | 5 | 57 | 62 |
| Missed conclusive | 0 | 1 | 1 |
| False positive | 0 | 0 | 0 |
| Coverage | 75.00% | 67.78% | 68.50% |
| Overall correct rate | 100.00% | 82.78% | 84.50% |
| Accuracy among evaluable conclusive | 100.00% | 100.00% | 100.00% |
| Avg cost UCS / Checklist | 2.80 / 2.90 | 6.83 / 6.69 | 6.425 / 6.31 |
| Avg test UCS / Checklist | 1.25 / 1.30 | 2.82 / 2.68 | 2.66 / 2.54 |

Interpretasi:

- Tidak ada diagnosis salah kategori (`incorrect_conclusive = 0`).
- Tidak ada false positive teramati (`false_positive = 0`).
- Akurasi pada kasus yang dapat dievaluasi konsisten **100%**.
- Terdapat 1 missed conclusive terdokumentasi (`EXT_DRV_045`, misleading evidence).
- Terdapat 30 observation-limited conclusive akibat early stopping UCS; bukan false positive.

### 2.3 Kesesuaian knowledge base

| Komponen | Jumlah aktual | Lokasi |
| :--- | ---: | :--- |
| Kategori diagnosis | 4 | `data/symptoms.json` |
| Gejala standar | 13 | `data/symptoms.json` |
| Pemeriksaan diagnostik | 7 | `data/diagnostic_tests.json` |
| Dataset baseline | 20 | `evaluation/evaluation_dataset.json` |
| Dataset extended | 180 | `data/extended_dataset.json` |
| Dataset combined | 200 | baseline + extended |

---

## 3. Kekurangan dan Tindakan

| No | Kekurangan | Dampak | Tindakan |
| :--- | :--- | :--- | :--- |
| 1 | 9 screenshot UI Progres ke-2 belum diambil | Bukti visual UI belum lengkap | Jalankan Streamlit, ambil screenshot sesuai `02-screenshot/DAFTAR_SCREENSHOT_YANG_HARUS_DIAMBIL.md` |
| 2 | `evaluation-combined.txt` ber-encoding UTF-16 | Sulit dibaca tool non-Windows | Simpan ulang sebagai UTF-8 |
| 3 | Ambang "syarat minimal project" tidak tertulis eksplisit | Status LULUS bergantung rubrik dosen | Konfirmasi ambang minimum ke dosen; dokumen ini memetakan bukti yang ada |

Perbaikan yang sudah dilakukan: `LAPORAN_PROGRES_2.md` sebelumnya menyebut 6 uji diagnostik; sudah dikoreksi menjadi **7 uji** sesuai `data/diagnostic_tests.json`.

---

## 4. Kesimpulan

- **Kriteria 1: TERPENUHI.** Kode berjalan tanpa error berdasarkan log unit test, validasi dataset, smoke test Streamlit, dan troubleshooting.
- **Kriteria 2: TERPENUHI BERDASARKAN BUKTI YANG ADA.** 10/10 simulasi PASS; evaluasi 200 kasus menghasilkan 0 incorrect conclusive, 0 false positive, dan akurasi evaluable 100%.
- **Belum ada skor numerik/rubrik resmi.** Penilaian akhir tetap mengikuti rubrik dosen.
- **Tindakan wajib sebelum penilaian visual:** lengkapi 9 screenshot UI Progres ke-2.
