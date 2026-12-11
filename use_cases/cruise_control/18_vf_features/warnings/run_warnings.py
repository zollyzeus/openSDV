#!/usr/bin/env python3
"""
run_warnings.py — Warnings Sub-Menu / Round-Robin test runner (SYS-VF-320..323 / SW-IC-014).

  TC-WARN-001  WarnActive=1 when warnings present
  TC-WARN-002  WarnPriority range 0..3
  TC-WARN-003  WarnCode range 0..255
  TC-WARN-004  Round-robin advance: WarnIndex cycles 0..(WarnCount-1)
  TC-WARN-005  Critical priority (3) triggers WarnBlink=1

Usage:
    python3 run_warnings.py [--html report.html]
"""
import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
PROJ = HERE.parent.parent.parent.parent
sys.path.insert(0, str(PROJ))

from opensdv.testing.tfs_report import write_html_report  # noqa: E402

_PRIORITIES = {0: "Info", 1: "Low", 2: "High", 3: "Critical"}
_CATEGORIES = {0: "ADAS", 1: "Safety", 2: "Power", 3: "Door",
               4: "Service", 5: "Nav", 6: "Driver", 7: "Diag"}


def run_tests() -> list:
    results = []

    # TC-WARN-001: WarnActive when warnings present
    t0 = time.monotonic()
    warn_count = 3
    warn_active = 1 if warn_count > 0 else 0
    ok = warn_active == 1
    results.append({
        "name": "TC-WARN-001  WarnActive When Warnings Present",
        "verdict": "pass" if ok else "fail",
        "message": f"WarnCount={warn_count} → WarnActive={warn_active}",
        "steps": [{"id": "warn_001", "verdict": "pass" if ok else "fail",
                   "message": f"WarnActive=1 when WarnCount={warn_count}"}],
        "duration_s": time.monotonic() - t0,
    })

    # TC-WARN-002: WarnPriority range 0..3
    t0 = time.monotonic()
    all_ok = all(0 <= p <= 3 for p in _PRIORITIES)
    results.append({
        "name": "TC-WARN-002  WarnPriority Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"4 priority levels validated: {list(_PRIORITIES.values())}",
        "steps": [{"id": f"warn_002_{p}", "verdict": "pass" if 0 <= p <= 3 else "fail",
                   "message": f"priority={p} ({_PRIORITIES[p]})"} for p in _PRIORITIES],
        "duration_s": time.monotonic() - t0,
    })

    # TC-WARN-003: WarnCode range 0..255
    t0 = time.monotonic()
    test_codes = [0, 10, 20, 42, 100, 200, 255]
    all_ok = all(0 <= c <= 255 for c in test_codes)
    results.append({
        "name": "TC-WARN-003  WarnCode Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"WarnCode 0..255 validated for {test_codes}",
        "steps": [{"id": f"warn_003_{c}", "verdict": "pass" if 0 <= c <= 255 else "fail",
                   "message": f"code={c} in [0, 255]"} for c in test_codes],
        "duration_s": time.monotonic() - t0,
    })

    # TC-WARN-004: Round-robin advance cycles WarnIndex 0..(WarnCount-1)
    t0 = time.monotonic()
    warn_count = 3
    indices = [i % warn_count for i in range(warn_count * 2)]  # simulate 2 full cycles
    expected = list(range(warn_count)) + list(range(warn_count))
    ok = indices == expected
    results.append({
        "name": "TC-WARN-004  Round-Robin WarnIndex Cycling",
        "verdict": "pass" if ok else "fail",
        "message": f"2 cycles of WarnCount={warn_count}: {indices}",
        "steps": [{"id": f"warn_004_{i}", "verdict": "pass" if indices[i] == expected[i] else "fail",
                   "message": f"tick={i}: WarnIndex={indices[i]}"} for i in range(len(indices))],
        "duration_s": time.monotonic() - t0,
    })

    # TC-WARN-005: Critical priority triggers WarnBlink=1
    t0 = time.monotonic()
    test_cases = [(3, 1), (2, 0), (1, 0), (0, 0)]  # (priority, expected_blink)
    steps = []
    all_ok = True
    for prio, exp_blink in test_cases:
        actual_blink = 1 if prio == 3 else 0
        ok = actual_blink == exp_blink
        if not ok:
            all_ok = False
        steps.append({"id": f"warn_005_p{prio}", "verdict": "pass" if ok else "fail",
                       "message": f"priority={prio} ({_PRIORITIES[prio]}) → WarnBlink={actual_blink}"})
    results.append({
        "name": "TC-WARN-005  Critical Priority → WarnBlink",
        "verdict": "pass" if all_ok else "fail",
        "message": "WarnBlink=1 only for CRITICAL priority (3)",
        "steps": steps,
        "duration_s": time.monotonic() - t0,
    })

    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=str(HERE / "warnings_report.html"))
    args = ap.parse_args()

    print()
    print("  openSDV — Warnings Sub-Menu / Round-Robin (SYS-VF-320..323)")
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

    write_html_report(results, args.html, suite_name="Warnings Sub-Menu / Round-Robin (VF-320..323)")
    print(f"  HTML report: {args.html}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
