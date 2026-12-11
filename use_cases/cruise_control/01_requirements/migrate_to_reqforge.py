#!/usr/bin/env python3
"""Migrate the cruise-control use case's hand-written requirement tables (system_requirements.md,
software_requirements.md) into reqforge (opensdv/core/reqforge.py), per Phase 1 item 4 of the
openSDV roadmap. Each system requirement becomes a `functional` reqforge Requirement; each
per-ECU software requirement becomes one too, linked to its owning ECU (`ecu` link), its parent
system requirement (`derived_from` link), and — where a 1:1 mapping is known — the ECU's
Application-layer C file (`impl_file` link) and unit-test file (`test_file` link).

Run once: `python3 use_cases/cruise_control/01_requirements/migrate_to_reqforge.py`.
Re-running is safe: existing IDs are skipped (reqforge's own idempotency), not duplicated.
After migrating, creates (or reuses) the baseline "cruise_control_v1" so Phase 1's baselining is
exercised on real data, not just synthetic test fixtures.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT))

from opensdv.core.reqforge import RequirementStore  # noqa: E402

# ECU name -> (reqforge requirement-id prefix used in software_requirements.md, impl file, test file)
ECU_INFO = {
    "CruiseControl": {
        "prefix": "SW-CC",
        "impl_file": "use_cases/cruise_control/06_src/Application/CruiseControl/CruiseControl.c",
        "test_file": "use_cases/cruise_control/07_unit_tests/test_cruise_control.py",
    },
    "SteeringController": {
        "prefix": "SW-SC",
        "impl_file": "use_cases/cruise_control/06_src/Application/SteeringController/SteeringController.c",
        "test_file": "use_cases/cruise_control/07_unit_tests/test_steering_controller.py",
    },
    "InstrumentCluster": {
        "prefix": "SW-IC",
        "impl_file": "use_cases/cruise_control/06_src/Application/InstrumentCluster/InstrumentCluster.c",
        "test_file": None,  # no dedicated unit test file exists yet — a real, honest gap
    },
    "HeadUnit": {
        "prefix": "SW-HU",
        "impl_file": "use_cases/cruise_control/06_src/Application/HeadUnit/HeadUnit.c",
        "test_file": "use_cases/cruise_control/07_unit_tests/test_head_unit.py",
    },
    "BodyControl": {
        "prefix": "SW-BCM",
        "impl_file": "use_cases/cruise_control/06_src/Application/BodyControl/BodyControl.c",
        "test_file": "use_cases/cruise_control/07_unit_tests/test_body_control.py",
    },
}

def _split_row(line):
    """Split a markdown table row '| a | b | c |' into ['a', 'b', 'c'], or None if `line`
    is not a table row at all (doesn't start and end with '|')."""
    line = line.strip()
    if not (line.startswith("|") and line.endswith("|")):
        return None
    return [cell.strip() for cell in line[1:-1].split("|")]


def _parse_table_rows(text, heading_marker):
    """Return rows (as lists of cell strings, any column count) of the first markdown table
    found after a line containing `heading_marker`. Skips the header row and the `|---|---|`
    separator row."""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if heading_marker in l), None)
    if start is None:
        raise ValueError(f"heading marker {heading_marker!r} not found")
    rows = []
    in_table = False
    for line in lines[start:]:
        cells = _split_row(line)
        if cells is None:
            if in_table:
                break  # table ended
            continue
        if all(c.strip("-") == "" for c in cells):
            continue  # separator row (|---|---|)
        if not in_table:
            in_table = True
            continue  # header row
        rows.append(cells)
    return rows


def migrate_system_requirements(store):
    text = (HERE / "system_requirements.md").read_text(encoding="utf-8")
    rows = _parse_table_rows(text, "| ID | Requirement | Priority | Verification |")
    added, skipped = [], []
    for req_id, requirement, priority, verification in rows:
        vm = verification.strip().lower()
        vm = {"test": "test", "inspect": "inspect", "analyze": "analyze", "demonstrate": "demonstrate"}.get(vm, "test")
        if store.get(req_id) is not None:
            skipped.append(req_id)
            continue
        store.add(id=req_id, text=requirement, type="functional", verification_method=vm,
                   priority=priority.strip(), status="implemented",
                   rationale="Migrated from use_cases/cruise_control/01_requirements/system_requirements.md")
        added.append(req_id)
    return added, skipped


def migrate_software_requirements(store):
    text = (HERE / "software_requirements.md").read_text(encoding="utf-8")
    added, skipped = [], []
    for ecu, info in ECU_INFO.items():
        heading = f"## {ecu} ECU" if ecu != "BodyControl" else "## BodyControl ECU"
        try:
            rows = _parse_table_rows(text, heading)
        except ValueError:
            # headings vary slightly in wording per section; fall back to the ID prefix
            rows = [r for r in _parse_table_rows(text, "| ID | Requirement | Derived From |")
                    if r[0].startswith(info["prefix"])]
        for req_id, requirement, derived_from, *_ in rows:
            if not req_id.startswith(info["prefix"]):
                continue
            if store.get(req_id) is not None:
                skipped.append(req_id)
                continue
            links = [{"type": "ecu", "ref": ecu}]
            if store.get(derived_from.strip()) is not None or derived_from.strip().startswith("SYS-REQ") \
               or derived_from.strip().startswith("SW-"):
                links.append({"type": "derived_from", "ref": derived_from.strip()})
            if info["impl_file"]:
                links.append({"type": "impl_file", "ref": info["impl_file"]})
            if info["test_file"]:
                links.append({"type": "test_file", "ref": info["test_file"]})
            store.add(id=req_id, text=requirement, type="functional", verification_method="test",
                       priority="M", status="implemented", links=links,
                       rationale="Migrated from use_cases/cruise_control/01_requirements/software_requirements.md")
            added.append(req_id)
    return added, skipped


def main():
    store = RequirementStore()
    sys_added, sys_skipped = migrate_system_requirements(store)
    sw_added, sw_skipped = migrate_software_requirements(store)
    print(f"System requirements: {len(sys_added)} added, {len(sys_skipped)} already present")
    print(f"Software requirements: {len(sw_added)} added, {len(sw_skipped)} already present")
    if store.get_baseline("cruise_control_v1") is None:
        baseline = store.create_baseline("cruise_control_v1")
        print(f"Created baseline cruise_control_v1 ({baseline['count']} requirements)")
    else:
        print("Baseline cruise_control_v1 already exists — not overwritten")


if __name__ == "__main__":
    main()
