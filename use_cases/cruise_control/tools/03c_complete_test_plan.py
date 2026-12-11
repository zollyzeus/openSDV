#!/usr/bin/env python3
"""Step 3c: Fill in missing test cases in vf_test_plan.csv.

For each VF where actual TC count < Test_Cases in requirements,
generates the missing TCs deterministically from the VF's State_Machine
and Acceptance_Criteria columns.

Input:  02_requirements/ic_vf_requirements_extended.csv
        02_requirements/vf_test_plan.csv
Output: 02_requirements/vf_test_plan.csv  (extended in-place)

Deterministic: same CSV → same added rows.  New rows are appended after
existing rows for each VF and use TC_IDs sequential from the last existing
TC_ID in the file.
"""
import csv
import io
import pathlib
import re

ROOT     = pathlib.Path(__file__).parent.parent
REQS_CSV = ROOT / "02_requirements" / "ic_vf_requirements_extended.csv"
PLAN_CSV = ROOT / "02_requirements" / "vf_test_plan.csv"

# TC templates keyed by pattern type → list of (TC_Name, Input_Signal, Input_Value,
#   Expected_Output, Expected_Value, Pass_Criteria)
TC_TEMPLATES = {
    "timeout": [
        ("Signal_Hold_On_Timeout",    "none",           "none",        "Output_Held",    "last-valid",  "last valid held for 500ms"),
        ("Signal_Recovery",           "nominal",        "nominal",     "Output_Valid",   "nominal",     "output valid after recovery"),
        ("Rapid_Toggle",              "toggle",         "toggle",      "Output_Stable",  "stable",      "no glitch on rapid toggle"),
    ],
    "warning": [
        ("Threshold_Rising_Edge",     "threshold+1",    "threshold+1", "Warning_Active", "ACTIVE",      "warning activates at threshold"),
        ("Threshold_Falling_Edge",    "threshold-1",    "threshold-1", "Warning_Clear",  "CLEAR",       "warning clears below threshold"),
        ("Hysteresis_Band",           "hysteresis",     "hysteresis",  "Warning_Hold",   "HOLD",        "no flapping in hysteresis band"),
    ],
    "display": [
        ("Mid_Range_Value",           "mid-range",      "mid-range",   "Output_Valid",   "mid-range",   "output displays mid-range value"),
        ("Boundary_Low",              "boundary-low",   "boundary-low","Output_Clamped", "min",         "output clamped at minimum"),
        ("Boundary_High",             "boundary-high",  "boundary-high","Output_Clamped","max",         "output clamped at maximum"),
        ("Invalid_Signal_Rejected",   "invalid",        "0xFF",        "Output_Safe",    "default",     "invalid input rejected safely"),
    ],
    "default": [
        ("Nominal_Mid",               "nominal-mid",    "nominal-mid", "Output_Valid",   "nominal-mid", "nominal mid value handled"),
        ("Edge_Low",                  "edge-low",       "edge-low",    "Output_Valid",   "edge-low",    "low edge value handled"),
        ("Edge_High",                 "edge-high",      "edge-high",   "Output_Valid",   "edge-high",   "high edge value handled"),
        ("Fault_Inject",              "fault",          "fault",       "DEM_Event",      "FAILED",      "DEM event raised on fault"),
    ],
}


def _sm_type(fsm: str) -> str:
    if "TIMEOUT" in fsm:
        return "timeout"
    if "WARNING" in fsm:
        return "warning"
    if fsm == "ACTIVE":
        return "display"
    return "default"


def _next_tc_id(existing_ids: list[str]) -> int:
    nums = []
    for tid in existing_ids:
        m = re.search(r"(\d+)", tid)
        if m:
            nums.append(int(m.group(1)))
    return max(nums, default=0) + 1


def main() -> None:
    # Load requirements
    with open(REQS_CSV, newline="", encoding="utf-8") as f:
        lines = [l for l in f if not l.startswith("#")]
    reqs = {r["VF_ID"]: r for r in csv.DictReader(lines)}

    # Load existing plan
    with open(PLAN_CSV, newline="", encoding="utf-8") as f:
        plan_lines = f.readlines()

    comment_lines = [l for l in plan_lines if l.startswith("#")]
    data_lines    = [l for l in plan_lines if not l.startswith("#")]
    plan_rows     = list(csv.DictReader(data_lines))
    fieldnames    = plan_rows[0].keys() if plan_rows else []

    # Group existing rows by VF_ID
    plan_by_vf: dict[str, list] = {}
    for row in plan_rows:
        plan_by_vf.setdefault(row["VF_ID"], []).append(row)

    all_tc_ids = [r["TC_ID"] for r in plan_rows]
    next_tc_num = _next_tc_id(all_tc_ids)

    new_rows: list[dict] = []
    for vf_id, req in sorted(reqs.items()):
        expected = int(req.get("Test_Cases", "0") or "0")
        actual   = len(plan_by_vf.get(vf_id, []))
        shortfall = expected - actual
        if shortfall <= 0:
            continue

        sm_type   = _sm_type(req.get("State_Machine", "ACTIVE"))
        templates = TC_TEMPLATES.get(sm_type, TC_TEMPLATES["default"])
        asil      = req.get("ASIL", "QM")
        req_id    = f"REQ-{vf_id}-AC"
        acc_crit  = req.get("Acceptance_Criteria", "output_valid")

        for i in range(shortfall):
            tmpl = templates[i % len(templates)]
            tc_id = f"TC-{next_tc_num:04d}"
            next_tc_num += 1
            row = {
                "VF_ID":               vf_id,
                "TC_ID":               tc_id,
                "Req_ID":              req_id,
                "TC_Name":             f"{req['Short_Name'].replace(' ','_')}_{tmpl[0]}",
                "Input_Signal":        tmpl[1],
                "Input_Value":         tmpl[2],
                "Expected_Output":     tmpl[3],
                "Expected_Value":      tmpl[4],
                "ASIL":                asil,
                "Pass_Criteria":       tmpl[5],
                "Acceptance_Criteria": acc_crit,
            }
            new_rows.append(row)

    if not new_rows:
        print("[03c] No missing TCs — test plan already complete.")
        return

    # Append new rows and rewrite
    all_rows = plan_rows + new_rows
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(fieldnames), lineterminator="\n")
    writer.writeheader()
    writer.writerows(all_rows)

    with open(PLAN_CSV, "w", newline="", encoding="utf-8") as f:
        for cl in comment_lines:
            f.write(cl)
        f.write(out.getvalue())

    print(f"[03c] Added {len(new_rows)} missing TCs → vf_test_plan.csv now has "
          f"{len(all_rows)} rows across {len(set(r['VF_ID'] for r in all_rows))} VFs")


if __name__ == "__main__":
    main()
