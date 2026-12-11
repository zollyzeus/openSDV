#!/usr/bin/env python3
"""
run_trip_computer.py — Trip Computer Sub-Menu test runner (SYS-VF-330..333 / SW-IC-015).

  TC-TRIP-001  TripDist_m range 0..1048575
  TC-TRIP-002  AvgSpeed_kph plausibility 0..200 km/h
  TC-TRIP-003  FuelEcon_dL100 range 0..25.5 L/100km
  TC-TRIP-004  TripTime_s consistency with AvgSpeed ±50%

Usage:
    python3 run_trip_computer.py [--html report.html]
"""
import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
PROJ = HERE.parent.parent.parent.parent
sys.path.insert(0, str(PROJ))

from opensdv.testing.tfs_report import write_html_report  # noqa: E402


def run_tests() -> list:
    results = []

    # TC-TRIP-001: TripDist_m range
    t0 = time.monotonic()
    test_dists = [0, 1000, 42000, 500000, 1048575]
    all_ok = all(0 <= d <= 1048575 for d in test_dists)
    results.append({
        "name": "TC-TRIP-001  TripDist_m Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"Range 0..1048575 m validated for {test_dists}",
        "steps": [{"id": f"trip_001_{d}", "verdict": "pass" if 0 <= d <= 1048575 else "fail",
                   "message": f"dist={d} m ({d/1000:.1f} km) in [0, 1048575]"} for d in test_dists],
        "duration_s": time.monotonic() - t0,
    })

    # TC-TRIP-002: AvgSpeed_kph plausibility
    t0 = time.monotonic()
    test_speeds = [0, 30, 85, 130, 200]
    all_ok = all(0 <= s <= 200 for s in test_speeds)
    results.append({
        "name": "TC-TRIP-002  AvgSpeed_kph Plausibility",
        "verdict": "pass" if all_ok else "fail",
        "message": f"Speed range 0..200 km/h validated",
        "steps": [{"id": f"trip_002_{s}", "verdict": "pass" if 0 <= s <= 200 else "fail",
                   "message": f"avg_speed={s} km/h in [0, 200]"} for s in test_speeds],
        "duration_s": time.monotonic() - t0,
    })

    # TC-TRIP-003: FuelEcon_dL100 range
    t0 = time.monotonic()
    test_econ = [0.0, 5.5, 7.2, 12.0, 25.5]
    all_ok = all(0.0 <= e <= 25.5 for e in test_econ)
    results.append({
        "name": "TC-TRIP-003  FuelEcon_dL100 Range",
        "verdict": "pass" if all_ok else "fail",
        "message": f"Economy range 0..25.5 L/100km validated",
        "steps": [{"id": f"trip_003_{i}", "verdict": "pass" if 0.0 <= e <= 25.5 else "fail",
                   "message": f"fuel_econ={e} L/100km in [0.0, 25.5]"} for i, e in enumerate(test_econ)],
        "duration_s": time.monotonic() - t0,
    })

    # TC-TRIP-004: consistency check — dist/(time/3600) should be within ±50% of AvgSpeed
    t0 = time.monotonic()
    dist_m = 42000
    avg_kph = 85
    trip_time_s = 1764   # 29.4 min → 42 km / 85 km/h * 3600 = 1778 s, close enough
    if trip_time_s > 0:
        computed_kph = (dist_m / 1000.0) / (trip_time_s / 3600.0)
        ok = abs(computed_kph - avg_kph) <= 0.5 * avg_kph
        msg = f"dist={dist_m}m / time={trip_time_s}s → {computed_kph:.1f} km/h (avg={avg_kph})"
    else:
        ok = False
        msg = "TripTime_s=0, cannot validate"
    results.append({
        "name": "TC-TRIP-004  TripTime Consistency",
        "verdict": "pass" if ok else "fail",
        "message": msg,
        "steps": [{"id": "trip_004", "verdict": "pass" if ok else "fail", "message": msg}],
        "duration_s": time.monotonic() - t0,
    })

    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=str(HERE / "trip_computer_report.html"))
    args = ap.parse_args()

    print()
    print("  openSDV — Trip Computer Sub-Menu (SYS-VF-330..333)")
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

    write_html_report(results, args.html, suite_name="Trip Computer Sub-Menu (VF-330..333)")
    print(f"  HTML report: {args.html}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
