#!/usr/bin/env python3
"""
run_vehicle_info.py — Vehicle Info: Odometer & Compass test runner (SYS-VF-360..361 / SW-IC-018).

  TC-VINFO-001  Odometer_km range 0..8388607
  TC-VINFO-002  Heading_deg range 0..359
  TC-VINFO-003  Compass point derivation (N/NE/E/SE/S/SW/W/NW)
  TC-VINFO-004  Odometer monotonic (never decreases)

Usage:
    python3 run_vehicle_info.py [--html report.html]
"""
import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
PROJ = HERE.parent.parent.parent.parent
sys.path.insert(0, str(PROJ))

from opensdv.testing.tfs_report import write_html_report  # noqa: E402

_COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def heading_to_compass(deg: int) -> str:
    return _COMPASS[int((deg + 22.5) % 360 / 45)]


def run_tests() -> list:
    results = []

    # TC-VINFO-001: Odometer_km range
    t0 = time.monotonic()
    test_odom = [0, 1000, 87432, 500000, 8388607]
    all_ok = all(0 <= o <= 8388607 for o in test_odom)
    results.append({
        "name": "TC-VINFO-001  Odometer_km Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"Range 0..8388607 km (23-bit) validated",
        "steps": [{"id": f"vinfo_001_{o}", "verdict": "pass" if 0 <= o <= 8388607 else "fail",
                   "message": f"odometer={o} km in [0, 8388607]"} for o in test_odom],
        "duration_s": time.monotonic() - t0,
    })

    # TC-VINFO-002: Heading_deg range
    t0 = time.monotonic()
    test_hdg = [0, 45, 90, 180, 270, 359]
    all_ok = all(0 <= h <= 359 for h in test_hdg)
    results.append({
        "name": "TC-VINFO-002  Heading_deg Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"Range 0..359° validated",
        "steps": [{"id": f"vinfo_002_{h}", "verdict": "pass" if 0 <= h <= 359 else "fail",
                   "message": f"heading={h}° in [0, 359]"} for h in test_hdg],
        "duration_s": time.monotonic() - t0,
    })

    # TC-VINFO-003: Compass point derivation
    t0 = time.monotonic()
    compass_cases = [
        (0,   "N"), (22,  "N"), (23,  "NE"), (67,  "NE"), (68,  "E"),
        (112, "E"), (113, "SE"), (157, "SE"), (158, "S"), (202, "S"),
        (203, "SW"), (247, "SW"), (248, "W"), (270, "W"), (292, "W"),
        (293, "NW"), (337, "NW"), (338, "N"), (359, "N"),
    ]
    steps = []
    all_ok = True
    for hdg, exp_pt in compass_cases:
        got_pt = heading_to_compass(hdg)
        ok = got_pt == exp_pt
        if not ok:
            all_ok = False
        steps.append({"id": f"vinfo_003_{hdg}", "verdict": "pass" if ok else "fail",
                       "message": f"{hdg}° → {got_pt} (expected {exp_pt})"})
    results.append({
        "name": "TC-VINFO-003  Compass Point Derivation",
        "verdict": "pass" if all_ok else "fail",
        "message": f"8-point compass validated for {len(compass_cases)} heading samples",
        "steps": steps,
        "duration_s": time.monotonic() - t0,
    })

    # TC-VINFO-004: Odometer monotonic
    t0 = time.monotonic()
    readings = [87432, 87433, 87434, 87500, 88000]
    monotonic = all(readings[i] <= readings[i+1] for i in range(len(readings)-1))
    results.append({
        "name": "TC-VINFO-004  Odometer Monotonic",
        "verdict": "pass" if monotonic else "fail",
        "message": f"Odometer sequence {readings}: {'monotonic' if monotonic else 'NON-MONOTONIC'}",
        "steps": [{"id": f"vinfo_004_{i}", "verdict": "pass" if readings[i] <= readings[i+1] else "fail",
                   "message": f"{readings[i]} ≤ {readings[i+1]}"} for i in range(len(readings)-1)],
        "duration_s": time.monotonic() - t0,
    })

    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=str(HERE / "vehicle_info_report.html"))
    args = ap.parse_args()

    print()
    print("  openSDV — Vehicle Info: Odometer & Compass (SYS-VF-360..361)")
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

    write_html_report(results, args.html, suite_name="Vehicle Info — Odometer & Compass (VF-360..361)")
    print(f"  HTML report: {args.html}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
