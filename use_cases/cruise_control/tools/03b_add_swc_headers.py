#!/usr/bin/env python3
"""Step 3b: Prepend traceability headers to SWC .c files.

Input:  02_requirements/ic_vf_requirements_extended.csv
        06_embedded/ic_swc/*.c
Output: 06_embedded/ic_swc/*.c  (traceability header prepended if missing)

Deterministic: idempotent — only adds header if not already present.
"""
import csv
import io
import pathlib
from collections import defaultdict

ROOT     = pathlib.Path(__file__).parent.parent
EXT_CSV  = ROOT / "02_requirements" / "ic_vf_requirements_extended.csv"
SWC_DIR  = ROOT / "06_embedded" / "ic_swc"

MARKER = "Traceability: IC_SWC_Composition.arxml"


def _load_swc_vfs(path: pathlib.Path) -> dict:
    """Return {swc: (sorted_vf_ids, min_cycle_ms)}."""
    swc_data = defaultdict(lambda: {"vfs": [], "cycles": []})
    with open(path, newline="", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#"):
                break
        f.seek(0)
        lines = [l for l in f if not l.startswith("#")]
    reader = csv.DictReader(io.StringIO("".join(lines)))
    for row in reader:
        swc = row["SWC"].strip()
        swc_data[swc]["vfs"].append(row["VF_ID"].strip())
        cycle = int(row["Cycle_ms"]) if row["Cycle_ms"].isdigit() and int(row["Cycle_ms"]) > 0 else 1000
        swc_data[swc]["cycles"].append(cycle)
    result = {}
    for swc, d in swc_data.items():
        result[swc] = (sorted(d["vfs"]), min(d["cycles"]))
    return result


def main():
    swc_info = _load_swc_vfs(EXT_CSV)
    c_files  = sorted(SWC_DIR.glob("*.c"))
    modified = 0
    skipped  = 0

    for c_file in c_files:
        content = c_file.read_text(encoding="utf-8")
        if MARKER in content:
            skipped += 1
            continue

        # Derive SWC name from filename (e.g. SpeedoSWC.c → SpeedoSWC)
        swc_name = c_file.stem
        vf_ids, cycle_ms = swc_info.get(swc_name, ([], 10))
        vf_list = ", ".join(vf_ids) if vf_ids else "N/A"

        header = (
            f"/* Traceability: IC_SWC_Composition.arxml::{swc_name}_IB::RE_{swc_name}_{cycle_ms}ms\n"
            f" * Requirements: ic_vf_requirements_extended.csv VFs: {vf_list}\n"
            f" * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py\n"
            f" */\n"
        )
        c_file.write_text(header + content, encoding="utf-8")
        modified += 1

    print(f"[03b] Added traceability headers to {modified} SWC files ({skipped} already had headers)")


if __name__ == "__main__":
    main()
