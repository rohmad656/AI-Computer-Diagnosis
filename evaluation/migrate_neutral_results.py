"""Inject 'inconclusive' for new tests into all datasets. Idempotent.

Run: python -m evaluation.migrate_neutral_results

Perubahan dilakukan secara tekstual (surgical) agar format asli file
dataset tidak berubah; hanya baris `"<test_id>": "inconclusive"` yang
ditambahkan ke objek hasil tiap kasus.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NEW_TESTS = (
    "test_gpu_temperature", "test_thermal_throttling",
    "test_driver_version_check", "test_disk_surface_scan",
    "test_ram_slot_isolation",
)
TARGETS = (
    (ROOT / "data/extended_dataset.json", "cases", "simulated_test_results"),
    (ROOT / "evaluation/evaluation_dataset.json", "test_cases", "simulated_results"),
    (ROOT / "evaluation/skenario_tak_lazim.json", "scenarios", "simulated_results"),
    (ROOT / "data/test_cases.json", "test_cases", "simulated_test_results"),
)

OPEN_RE = re.compile(r'^(\s*)"([^"]+)": \{$')
CLOSE_RE = re.compile(r'^\s*\},?$')
ENTRY_RE = re.compile(r'^\s*"([^"]+)":')


def inject_missing(text: str, results_key: str) -> tuple[str, bool]:
    """Tambahkan entry baru ke setiap objek hasil pada teks JSON."""
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)
    changed = False
    while i < n:
        line = lines[i]
        m = OPEN_RE.match(line)
        if m is not None and m.group(2) == results_key:
            indent = m.group(1) + "  "
            out.append(line)
            i += 1
            # Kumpulkan baris entry sampai baris tutup objek.
            entry_lines: list[str] = []
            while i < n and not CLOSE_RE.match(lines[i]):
                entry_lines.append(lines[i])
                i += 1
            present = set()
            for el in entry_lines:
                em = ENTRY_RE.match(el)
                if em is not None:
                    present.add(em.group(1))
            missing = [t for t in NEW_TESTS if t not in present]
            if missing:
                # Semua entry kecuali yang terakhir harus diakhiri koma.
                fixed: list[str] = []
                for el in entry_lines:
                    s = el.rstrip()
                    if not s.endswith(","):
                        el = s + ","
                    fixed.append(el)
                for t in missing:
                    if t is missing[-1]:
                        fixed.append(f'{indent}"{t}": "inconclusive"')
                    else:
                        fixed.append(f'{indent}"{t}": "inconclusive",')
                out.extend(fixed)
                changed = True
            else:
                out.extend(entry_lines)
            if i < n:
                out.append(lines[i])
                i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out), changed


def main() -> None:
    for path, key, results_key in TARGETS:
        data = json.loads(path.read_text(encoding="utf-8"))
        text = path.read_text(encoding="utf-8")
        new_text, changed = inject_missing(text, results_key)
        if changed:
            path.write_text(new_text, encoding="utf-8")
        print(f"{path.name}: {'updated' if changed else 'no change'}")


if __name__ == "__main__":
    main()
