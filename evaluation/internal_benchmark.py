"""Internal benchmark runner for UCS algorithm execution time measurement.

Mengukur waktu eksekusi algoritma UCS secara internal (tanpa overhead UI, IO, dll).
Mengikuti metodologi evaluasi internal dengan 20 pengulangan per kasus.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from pathlib import Path
from typing import Any

from core.diagnosis import (
    apply_test_result,
    evaluate_diagnosis,
    get_next_recommended_test,
    initialize_diagnosis,
)
from core.knowledge_base import load_diagnostic_tests, load_symptoms

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = PROJECT_ROOT / "evaluation" / "evaluation_dataset.json"
EXTENDED_PATH = PROJECT_ROOT / "data" / "extended_dataset.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "evaluation" / "results" / "internal_benchmark"

ITERATIONS_PER_CASE = 20


def load_baseline(path: Path = BASELINE_PATH) -> list[dict[str, Any]]:
    """Muat kasus evaluasi baseline."""
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    return data["test_cases"]


def normalise_extended_case(case: dict[str, Any]) -> dict[str, Any]:
    """Map extended-dataset fields onto the baseline schema."""
    return {
        "case_id": case["id"],
        "category": case["primary_category"],
        "name": case.get("name", f"Extended case {case['id']}"),
        "initial_symptoms": case["initial_symptoms"],
        "simulated_results": case["simulated_test_results"],
        "expected_supporting_evidence": case["expected_supporting_evidence"],
        "expected_contradicting_evidence": case["expected_contradicting_evidence"],
        "expected_diagnosis": case["expected_diagnosis"],
        "expected_status": case["expected_status"],
    }


def load_extended(path: Path = EXTENDED_PATH) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    return [normalise_extended_case(case) for case in data["cases"]]


def load_kb_for_benchmark() -> tuple[dict, dict, dict]:
    """Muat Knowledge Base sekali di luar loop pengukuran."""
    symptoms_data = load_symptoms()
    tests_data = load_diagnostic_tests()
    symptoms = {s["id"]: s for s in symptoms_data["symptoms"]}
    categories = {c["id"]: c for c in load_symptoms()["categories"]}
    tests = {t["id"]: t for t in tests_data["tests"]}
    return symptoms, categories, tests


def run_ucs_single_case(
    case: dict[str, Any],
    symptoms: dict,
    categories: dict,
    tests: dict,
) -> float:
    """Jalankan UCS untuk satu kasus dan kembalikan waktu eksekusi dalam nanodetik.

    Mengukur HANYA waktu eksekusi algoritma UCS (get_next_recommended_test loop),
    tidak termasuk pemuatan KB, inisialisasi state, atau overhead lainnya.
    """
    # Inisialisasi state diagnosis (di luar pengukuran)
    state = initialize_diagnosis(case["initial_symptoms"])

    simulated_results = case["simulated_results"]

    # Mulai pengukuran waktu eksekusi UCS
    start_ns = time.perf_counter_ns()

    # Loop UCS: get_next_recommended_test -> apply_test_result -> evaluate
    while True:
        # Cek goal state
        from core.diagnosis import is_goal_state, get_next_recommended_test, apply_test_result

        if is_goal_state(state):
            break

        next_test = get_next_recommended_test(state)
        if next_test is None:
            break

        test_id = next_test["id"]
        if test_id not in simulated_results:
            # Seharusnya tidak terjadi dengan dataset yang valid
            break

        outcome = simulated_results[test_id]
        state = apply_test_result(state, test_id, outcome)

    end_ns = time.perf_counter_ns()
    return end_ns - start_ns


def run_benchmark_for_case(
    case: dict[str, Any],
    symptoms: dict,
    categories: dict,
    tests: dict,
    iterations: int = ITERATIONS_PER_CASE,
) -> dict[str, Any]:
    """Jalankan benchmark untuk satu kasus dengan N iterasi."""
    times_ns: list[int] = []

    for i in range(iterations):
        elapsed_ns = run_ucs_single_case(case, symptoms, categories, tests)
        times_ns.append(elapsed_ns)

    # Konversi ke milidetik
    times_ms = [t / 1_000_000 for t in times_ns]

    # Hitung statistik
    mean_ms = statistics.mean(times_ms)
    median_ms = statistics.median(times_ms)

    # Mode: gunakan statistics.mode, handle no unique mode
    try:
        mode_ms = statistics.mode(times_ms)
    except statistics.StatisticsError:
        mode_ms = None

    stdev_ms = statistics.stdev(times_ms) if len(times_ms) > 1 else 0.0
    min_ms = min(times_ms)
    max_ms = max(times_ms)

    return {
        "case_id": case["case_id"],
        "category": case["category"],
        "iterations": iterations,
        "times_ms": times_ms,
        "mean_ms": mean_ms,
        "median_ms": median_ms,
        "mode_ms": mode_ms,
        "stdev_ms": stdev_ms,
        "min_ms": min_ms,
        "max_ms": max_ms,
    }


def run_internal_benchmark(
    cases: list[dict[str, Any]],
    output_dir: Path,
    iterations: int = ITERATIONS_PER_CASE,
) -> dict[str, Any]:
    """Jalankan benchmark internal untuk semua kasus."""
    # Muat KB sekali
    symptoms, categories, tests = load_kb_for_benchmark()

    results = []
    for case in cases:
        print(f"Benchmarking {case['case_id']} ({case['category']})...")
        result = run_benchmark_for_case(case, symptoms, categories, tests, iterations)
        results.append(result)

    # Simpan hasil mentah
    raw_path = output_dir / "benchmark_raw.json"
    output_dir.mkdir(parents=True, exist_ok=True)
    with raw_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # Simpan CSV ringkasan per kasus
    summary_path = output_dir / "summary_per_case.csv"
    with summary_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "case_id", "category", "iterations",
            "mean_ms", "median_ms", "mode_ms", "stdev_ms",
            "min_ms", "max_ms"
        ])
        for r in results:
            writer.writerow([
                r["case_id"], r["category"], r["iterations"],
                f"{r['mean_ms']:.4f}",
                f"{r['median_ms']:.4f}",
                f"{r['mode_ms']:.4f}" if r["mode_ms"] is not None else "N/A",
                f"{r['stdev_ms']:.4f}",
                f"{r['min_ms']:.4f}",
                f"{r['max_ms']:.4f}",
            ])

    # Hitung statistik keseluruhan
    all_times = []
    for r in results:
        all_times.extend(r["times_ms"])

    if all_times:
        overall = {
            "total_cases": len(results),
            "total_measurements": len(all_times),
            "iterations_per_case": ITERATIONS_PER_CASE,
            "overall_mean_ms": statistics.mean(all_times),
            "overall_median_ms": statistics.median(all_times),
            "overall_stdev_ms": statistics.stdev(all_times) if len(all_times) > 1 else 0.0,
            "overall_min_ms": min(all_times),
            "overall_max_ms": max(all_times),
        }
    else:
        overall = {}

    summary_path = output_dir / "summary_overall.json"
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(overall, f, ensure_ascii=False, indent=2)

    return {
        "per_case": results,
        "overall": overall,
        "raw_data_path": str(raw_path),
        "summary_csv_path": str(summary_path),
        "summary_json_path": str(summary_path),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Internal benchmark untuk pengukuran waktu eksekusi UCS."
    )
    parser.add_argument(
        "--mode",
        choices=("baseline", "extended", "combined"),
        default="combined",
        help="Dataset yang dievaluasi (default: combined)",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=ITERATIONS_PER_CASE,
        help=f"Jumlah iterasi per kasus (default: {ITERATIONS_PER_CASE})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Direktori output (default: evaluation/results/internal_benchmark/)",
    )
    args = parser.parse_args()

    if args.mode == "baseline":
        cases = load_baseline()
    elif args.mode == "extended":
        cases = load_extended()
    else:
        baseline = load_baseline()
        extended = load_extended()
        cases = baseline + extended

    output_dir = args.output_dir or DEFAULT_OUTPUT_DIR

    print(f"Mode: {args.mode}")
    print(f"Kasus: {len(cases)}")
    print(f"Iterasi per kasus: {args.iterations}")
    print(f"Output dir: {output_dir}")

    result = run_internal_benchmark(cases, output_dir, args.iterations)

    print(f"\n=== BENCHMARK SELESAI ===")
    print(f"Hasil disimpan di: {output_dir}")
    if "overall" in result and result["overall"]:
        o = result["overall"]
        print(f"Total kasus: {o['total_cases']}")
        print(f"Total pengukuran: {o['total_measurements']}")
        print(f"Overall mean: {o['overall_mean_ms']:.4f} ms")
        print(f"Overall median: {o['overall_median_ms']:.4f} ms")
        print(f"Overall stdev: {o['overall_stdev_ms']:.4f} ms")


if __name__ == "__main__":
    main()