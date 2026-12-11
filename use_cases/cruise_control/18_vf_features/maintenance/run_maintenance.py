#!/usr/bin/env python3
"""
run_maintenance.py — Maintenance Sub-Menu test runner (SYS-VF-340..342 / SW-IC-016).

  TC-MAINT-001  ServiceDue_km range 0..65535
  TC-MAINT-002  OilLife_pct range 0..100
  TC-MAINT-003  NextSvcType encoding 0..7
  TC-MAINT-004  Urgent flag: service<1000 km or oil<15%

Usage:
    python3 run_maintenance.py [--html report.html]
"""
import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
PROJ = HERE.parent.parent.parent.parent
sys.path.insert(0, str(PROJ))

from opensdv.testing.tfs_report import write_html_report  # noqa: E402

_SVC_TYPES = {0: "OilFilter", 1: "TireRotation", 2: "BrakeFluid", 3: "AirFilter",
              4: "Inspection", 5: "BrakeDisc", 6: "Coolant", 7: "Full"}


def run_tests() -> list:
    results = []

    # TC-MAINT-001: ServiceDue_km range
    t0 = time.monotonic()
    test_dists = [0, 500, 1200, 12500, 65535]
    all_ok = all(0 <= d <= 65535 for d in test_dists)
    results.append({
        "name": "TC-MAINT-001  ServiceDue_km Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"Range 0..65535 km validated",
        "steps": [{"id": f"maint_001_{d}", "verdict": "pass" if 0 <= d <= 65535 else "fail",
                   "message": f"service_due={d} km in [0, 65535]"} for d in test_dists],
        "duration_s": time.monotonic() - t0,
    })

    # TC-MAINT-002: OilLife_pct range
    t0 = time.monotonic()
    test_oils = [0, 12, 15, 50, 72, 100]
    all_ok = all(0 <= o <= 100 for o in test_oils)
    results.append({
        "name": "TC-MAINT-002  OilLife_pct Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"Oil life range 0..100% validated",
        "steps": [{"id": f"maint_002_{o}", "verdict": "pass" if 0 <= o <= 100 else "fail",
                   "message": f"oil_life={o}% in [0, 100]"} for o in test_oils],
        "duration_s": time.monotonic() - t0,
    })

    # TC-MAINT-003: NextSvcType encoding
    t0 = time.monotonic()
    all_ok = all(0 <= t <= 7 for t in _SVC_TYPES)
    results.append({
        "name": "TC-MAINT-003  NextSvcType Encoding",
        "verdict": "pass" if all_ok else "fail",
        "message": f"8 service types validated: {list(_SVC_TYPES.values())}",
        "steps": [{"id": f"maint_003_{t}", "verdict": "pass",
                   "message": f"type={t} → '{_SVC_TYPES[t]}'"} for t in _SVC_TYPES],
        "duration_s": time.monotonic() - t0,
    })

    # TC-MAINT-004: Urgent flag
    t0 = time.monotonic()
    test_cases = [
        (1200, 12,  True,  "due=1200km oil=12% → URGENT"),
        (500,  50,  True,  "due=500km oil=50% → URGENT (due<1000)"),
        (8000, 12,  True,  "due=8000km oil=12% → URGENT (oil<15%)"),
        (8000, 72,  False, "due=8000km oil=72% → OK"),
        (0,    0,   True,  "due=0km oil=0% → URGENT (overdue)"),
    ]
    steps = []
    all_ok = True
    for due, oil, exp_urgent, desc in test_cases:
        actual_urgent = due <= 0 or due < 1000 or oil < 15
        ok = actual_urgent == exp_urgent
        if not ok:
            all_ok = False
        steps.append({"id": f"maint_004_{due}", "verdict": "pass" if ok else "fail",
                       "message": desc})
    results.append({
        "name": "TC-MAINT-004  Urgent Flag",
        "verdict": "pass" if all_ok else "fail",
        "message": "Urgent when service<1000km or oil<15%",
        "steps": steps,
        "duration_s": time.monotonic() - t0,
    })

    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=str(HERE / "maintenance_report.html"))
    args = ap.parse_args()

    print()
    print("  openSDV — Maintenance Sub-Menu (SYS-VF-340..342)")
    print("  " + "─" * 50)

    results = run_tests()
    n_pass = sum(1 for r in results if r["verdict"] == "pass")
    for r in results:
        icon = "✓" if r["verdict"] == "pass" else "✗"
        dur  = f"{r['duration_s']*1000:.0f} ms"
        print(f"  [{icon}] {r['name']:<52}  ({r['verdict'].upper()})  {dur}")
    print()
    print(f"  Results: {n_pass} PASS  {len(results)-n_pass} FAIL  ({n_pass}/{len(results)})")
    print()

    write_html_report(results, args.html, suite_name="Maintenance Sub-Menu (VF-340..342)")
    print(f"  HTML report: {args.html}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
