#!/usr/bin/env python3
"""Generate RTM rows straight from the live reqforge store (Phase 1 item 5 of the openSDV
roadmap: "Generate RTM rows FROM reqforge data instead of hand-run batch scripts").

Writes/overwrites a "Reqforge" sheet in planning/RTM.xlsx — one row per reqforge Requirement,
in the same 10-column shape the "RTM" sheet uses (Phase, Item ID, Requirement, Priority, Status,
Impl File(s), Test File, Test Function, Commit, Notes) — alongside, not replacing, the existing
"RTM" sheet (which still holds the hand-run API-endpoint-catalogue rounds). Re-running this script
is the intended workflow: it always reflects the reqforge store as it stands right now.

Usage: python3 scripts/generate_rtm_from_reqforge.py [path/to/RTM.xlsx]
"""
import sys
from pathlib import Path

import openpyxl

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT))

from opensdv.core.reqforge import get_store  # noqa: E402

COLUMNS = ["Phase", "Item ID", "Requirement", "Priority", "Status",
           "Impl File(s)", "Test File", "Test Function", "Commit", "Notes"]


def write_sheet(wb, rows):
    if "Reqforge" in wb.sheetnames:
        del wb["Reqforge"]
    ws = wb.create_sheet("Reqforge")
    ws["A1"] = "OpenSDV — Requirements Traceability (generated from reqforge)"
    for col, header in enumerate(COLUMNS, start=1):
        ws.cell(row=2, column=col).value = header
    for r, row in enumerate(rows, start=3):
        for col, header in enumerate(COLUMNS, start=1):
            ws.cell(row=r, column=col).value = row.get(header, "")
    return ws


def main():
    rtm_path = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "planning" / "RTM.xlsx"
    rows = get_store().generate_rtm_rows()
    wb = openpyxl.load_workbook(rtm_path, data_only=False)
    write_sheet(wb, rows)
    wb.save(rtm_path)
    print(f"Wrote {len(rows)} reqforge-sourced rows to the 'Reqforge' sheet of {rtm_path}")


if __name__ == "__main__":
    main()
