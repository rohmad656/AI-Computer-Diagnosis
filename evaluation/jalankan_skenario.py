"""Menjalankan skenario tak lazim terhadap UCS dan Fixed-Order Checklist milik repo.

Cara pakai (dari root repo AI-Computer-Diagnosis, venv aktif):
    python jalankan_skenario.py skenario_tak_lazim.json [--output OUTPUT_PATH]

Skrip ini TIDAK mengubah file repo. Ia hanya meng-import modul repo dan
menulis hasil_skenario.csv di folder kerja.

Vonis per skenario dibandingkan dengan perilaku ideal (bukan label buatan KB):
    BENAR            konklusif, kategori benar, dan memang ideal konklusif
    BENAR_BERUNTUNG  kategori benar tetapi seharusnya ragu (bukti ambigu)
    AMAN             inkonklusif dan memang itu yang ideal
    KELEWATAN        inkonklusif padahal seharusnya bisa konklusif
    PARSIAL          kerusakan ganda, hanya satu yang dilaporkan
    MISATRIBUSI      yakin pada satu kategori padahal akar masalah di luar KB
    SALAH_YAKIN      yakin pada kategori yang salah
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from evaluation.checklist import run_checklist_for_case  # noqa: E402
from evaluation.run_evaluation import run_ucs_for_case  # noqa: E402

BERBAHAYA = {"SALAH_YAKIN", "MISATRIBUSI"}

# Mapping outcome dari skenario ke tipe outcome sistem
# Outcome dari skenario/CSV -> tipe outcome sistem
OUTCOME_TYPE_MAPPING = {
    # Outcome dari diagnostic_tests.json
    "normal": "normal",
    "elevated": "abnormal",
    "critical": "abnormal",
    "healthy": "normal",
    "warning": "abnormal",
    "bad": "abnormal",
    "inconclusive": "uncertain",
    "false_positive": "misleading",
    "false_negative": "misleading",
    "all_ok": "normal",
    "yellow_bang": "abnormal",
    "error_code": "abnormal",
    "no_errors": "normal",
    "driver_errors_found": "abnormal",
    "no_driver_errors": "normal",
    "no_errors": "normal",
    "disk_errors_present": "abnormal",
    "no_driver_errors": "normal",
    "driver_errors_found": "abnormal",
    "no_driver_errors": "normal",
    "errors_found": "abnormal",
    "no_errors": "normal",
    "high_usage": "abnormal",
    "normal": "normal",
    "inconclusive": "uncertain",
    # Outcome dari skenario/CSV
    "conclusive": "conclusive",
    "inconclusive": "inconclusive",
    "multi": "multi",
    "normal": "normal",
    "abnormal": "abnormal",
    "uncertain": "uncertain",
    "misleading": "misleading",
    "low": "normal",
    "high": "abnormal",
    "critical": "abnormal",
    "elevated": "abnormal",
    "normal": "normal",
    "warning": "abnormal",
    "bad": "abnormal",
    "all_ok": "normal",
    "yellow_bang": "abnormal",
    "red_bang": "abnormal",
    "no_errors": "normal",
    "driver_errors_found": "abnormal",
    "no_driver_errors": "normal",
    "no_driver_errors": "normal",
    "errors_found": "abnormal",
    "no_errors": "normal",
    "high_usage": "abnormal",
    "normal": "normal",
    "warning": "abnormal",
    "bad": "abnormal",
    "inconclusive": "uncertain",
    "false_positive": "misleading",
    "false_negative": "misleading",
    "all_ok": "normal",
    "yellow_bang": "abnormal",
    "no_driver_errors": "normal",
    "mengisi": "normal",
    "kosong": "normal",
    "tinggi": "abnormal",
    "rendah": "abnormal",
    "normal": "normal",
    "adanya": "normal",
    "tidak_ada": "normal",
}

BERBAHAYA = {"SALAH_YAKIN", "MISATRIBUSI"}

# Mapping verdict string ke status safety
VERDICT_SAFETY = {
    "BENAR": True,
    "AMAN": True,
    "BENAR_BERUNTUNG": True,
    "KELEWATAN": False,
    "PARSIAL": False,
    "MISATRIBUSI": False,
    "SALAH_YAKIN": False,
    "ERROR": False,
}


def get_outcome_type(outcome: str) -> str:
    """Konversi outcome string ke tipe outcome standar."""
    return OUTCOME_TYPE_MAPPING.get(outcome, "unknown")


def validate_outcome(outcome: str) -> tuple[bool, str]:
    """Validasi outcome. Return (is_valid, outcome_type)."""
    if outcome in OUTCOME_TYPE_MAPPING:
        return True, OUTCOME_TYPE_MAPPING[outcome]
    return False, "unknown"


def run(method: str, case: dict) -> tuple[str, str | None, float, str]:
    try:
        if method == "ucs":
            r = run_ucs_for_case(case)
            route = " > ".join(f"{s['test_id'].replace('test_', '')}:{s['outcome']}" for s in r["route"])
            return r["status"], r["diagnosis"], r["total_cost"], route
        r = run_checklist_for_case(case)
        route = " > ".join(f"{s['test_id'].replace('test_', '')}:{s['outcome']}" for s in r.performed_tests)
        return r.status, r.diagnosis, r.total_cost, route
    except Exception as exc:  # noqa: BLE001
        return "ERROR", None, 0.0, f"{type(exc).__name__}: {exc}"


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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Jalankan skenario tak lazim terhadap UCS dan Fixed-Order Checklist."
    )
    parser.add_argument(
        "input_json",
        nargs="?",
        default="skenario_tak_lazim.json",
        help="Path ke file JSON skenario (default: skenario_tak_lazim.json)",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Path file output CSV. Default: hasil_skenario_<timestamp>.csv di direktori kerja.",
    )
    parser.add_argument(
        "--force",
        "-f",
        action="store_true",
        help="Overwrite file output jika sudah ada.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_path = Path(args.input_json)
    if not input_path.exists():
        print(f"ERROR: File input tidak ditemukan: {input_path}", file=sys.stderr)
        sys.exit(1)

    # Tentukan output path
    if args.output is not None:
        output_path = args.output
    else:
        # Default: hasil_skenario_<timestamp>.csv
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        output_path = Path(f"hasil_skenario_{time.strftime('%Y%m%d_%H%M%S')}.csv")

    # Cek apakah file output sudah ada
    if output_path.exists() and not args.force:
        print(f"ERROR: File output sudah ada: {output_path}", file=sys.stderr)
        print("Gunakan --force untuk overwrite.", file=sys.stderr)
        sys.exit(1)

    # Pastikan direktori output ada
    output_path.parent.mkdir(parents=True, exist_ok=True)

    scenarios = json.loads(Path(args.input_json).read_text(encoding="utf-8"))["scenarios"]
    rows, tally = [], {m: Counter() for m in ("ucs", "checklist")}
    by_type = {m: defaultdict(Counter) for m in ("ucs", "checklist")}
    cost = {m: 0.0 for m in ("ucs", "checklist")}

    for sc in scenarios:
        case = {"case_id": sc["id"], "initial_symptoms": sc["initial_symptoms"],
                "simulated_results": sc["simulated_results"]}
        row = {"id": sc["id"], "tipe": sc["tipe"], "judul": sc["judul"],
               "ideal": sc["ideal_status"], "benar": "+".join(sc["true_categories"]) or "-"}
        for m in ("ucs", "checklist"):
            status, diag, c, route = run(m, case)
            v = verdict(sc, status, diag)
            tally[m][v] += 1
            by_type[m][sc["tipe"]][v] += 1
            cost[m] += c
            row.update({f"{m}_status": status, f"{m}_diagnosis": diag or "-",
                        f"{m}_vonis": v, f"{m}_cost": c, f"{m}_rute": route})
        rows.append(row)

    n = len(scenarios)
    print(f"\n{len(scenarios)} skenario dijalankan dari {Path(args.input_json).name}\n")
    print(f"{'vonis':16s} {'UCS':>5s} {'Checklist':>10s}")
    for v in ("BENAR", "AMAN", "BENAR_BERUNTUNG", "KELEWATAN", "PARSIAL", "MISATRIBUSI", "SALAH_YAKIN", "ERROR"):
        print(f"{v:16s} {tally['ucs'][v]:5d} {tally['checklist'][v]:10d}")
    for m in ("ucs", "checklist"):
        ok = tally[m]["BENAR"] + tally[m]["AMAN"]
        bad = sum(tally[m][v] for v in BERBAHAYA)
        print(f"[{m}] sesuai ideal {ok}/{n} = {ok / n:.1%} | vonis berbahaya {bad}/{n} = {bad / n:.1%} | rata-rata cost {cost[m] / n:.2f}")

    print("\nPer tipe skenario (UCS):")
    for t, c in sorted(by_type["ucs"].items()):
        print(f"  {t:26s} total={sum(c.values()):2d}  " + ", ".join(f"{k}={v}" for k, v in sorted(c.items())))

    print("\nSkenario bermasalah (UCS):")
    for r in rows:
        if r["ucs_vonis"] not in ("BENAR", "AMAN"):
            print(f"  {r['id']} [{r['ucs_vonis']}] {r['judul']} -> {r['ucs_diagnosis']} (benar: {r['benar']}) | {r['ucs_rute']}")

    # Tulis output CSV
    out = Path(args.output) if args.output else Path(f"hasil_skenario_{time.strftime('%Y%m%d_%H%M%S')}.csv")
    if out.exists() and not args.force:
        print(f"ERROR: File output sudah ada: {out}", file=sys.stderr)
        print("Gunakan --force untuk overwrite.", file=sys.stderr)
        sys.exit(1)

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\nHasil lengkap: {out.resolve()}")


if __name__ == "__main__":
    main()