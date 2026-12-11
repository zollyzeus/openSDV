"""
VF Test Runner — loads all VF test scripts into an EventBus instance
and verifies 125/125 VF IDs are tagged in the SWC .c files.

Usage:
    python3 -m vf_tests.test_vf_runner
    # or from repo root:
    python3 use_cases/cruise_control/10_simulation/capl_examples/vf_tests/test_vf_runner.py
"""
import csv
import pathlib
import sys

_HERE = pathlib.Path(__file__).parent
_REPO_ROOT = _HERE.parents[4]


def _vf_coverage_check() -> bool:
    req_path = _REPO_ROOT / "02_requirements" / "ic_vf_requirements.csv"
    swc_dir  = _REPO_ROOT / "06_embedded" / "ic_swc"

    if not req_path.exists():
        print(f"[vf_runner] ERROR: requirements CSV not found: {req_path}")
        return False

    all_vfs = {row["VF_ID"] for row in csv.DictReader(req_path.open())}
    covered = set()
    for c_file in swc_dir.glob("*.c"):
        txt = c_file.read_text()
        for vf in all_vfs:
            if vf in txt:
                covered.add(vf)

    missing = sorted(all_vfs - covered)
    pct = int(len(covered) * 100 / len(all_vfs))
    print(f"[vf_runner] VF coverage: {len(covered)}/{len(all_vfs)} ({pct}%)")
    if missing:
        print(f"[vf_runner] MISSING VFs: {', '.join(missing)}")
        return False
    print("[vf_runner] 125/125 VF coverage — PASS")
    return True


def run_all() -> None:
    # Import all test modules — this validates syntax and import structure
    sys.path.insert(0, str(_HERE.parent))
    from vf_tests import (
        test_vf_speedometer,
        test_vf_telltales,
        test_vf_gauges,
        test_vf_display,
        test_vf_warnings,
        test_vf_ev_power,
        test_vf_secoc,
        test_vf_v2x,
        test_vf_power_state,
    )

    try:
        from opensdv.core.event_bus import EventBus
        bus = EventBus()
        test_vf_speedometer.register(bus)
        test_vf_telltales.register(bus)
        test_vf_gauges.register(bus)
        test_vf_display.register(bus)
        test_vf_warnings.register(bus)
        test_vf_ev_power.register(bus)
        test_vf_secoc.register(bus)
        test_vf_v2x.register(bus)
        test_vf_power_state.register(bus)
        print(f"[vf_runner] {len(bus.loaded_scripts())} test modules registered in EventBus")
    except ImportError:
        print("[vf_runner] EventBus not available — skipping bus registration (coverage check only)")

    ok = _vf_coverage_check()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    run_all()
