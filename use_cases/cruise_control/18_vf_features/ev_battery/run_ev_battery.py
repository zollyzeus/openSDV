#!/usr/bin/env python3
"""
run_ev_battery.py — runs ev_battery.can (real CAPL) against vcan0,
independently verifies the decoded EVStatus (0x244) signals for VF-103
(electric range + plausibility), VF-104 (regen power), VF-105 (EV-ready
telltale), and emits an HTML test report.
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "..", "..", "..", "..")
DBC_PATH = os.path.join(HERE, "..", "..", "02_network_db", "cruise_control.dbc")
SCRIPT = os.path.join(HERE, "ev_battery.can")

sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(HERE, "..", "..", "05_model"))
import opensdv.core.can_io as can_io  # noqa: E402
import cantools  # noqa: E402
from opensdv.testing.tfs_report import write_html_report  # noqa: E402
from vf_models import EvStatus  # noqa: E402

CHECKS = [
    ("VF-103", "Electric Range", "ERange_km", 200, 40),
    ("VF-104", "Regen Power Flow", "RegenPower_kW", 15, -20),
    ("VF-105", "EV Ready Telltale", "EVReady", 1, 0),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="vcan0")
    ap.add_argument("--html", default=os.path.join(HERE, "ev_battery_report.html"))
    args = ap.parse_args()

    db = cantools.database.load_file(DBC_PATH)
    msg_def = db.get_message_by_frame_id(580)

    sock = can_io.open_socket(args.channel)
    proc = subprocess.Popen(
        [sys.executable, "-m", "opensdv", "capl", "run", SCRIPT,
         "--channel", args.channel, "--dbc", DBC_PATH],
        cwd=PROJ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    frames = []
    deadline = time.time() + 1.5
    while time.time() < deadline and len(frames) < 2:
        try:
            raw = sock.recv(16)
        except TimeoutError:
            continue
        can_id = int.from_bytes(raw[0:4], "little") & 0x1FFFFFFF
        if can_id == 580:
            dlc = raw[4]
            frames.append(msg_def.decode(bytes(raw[8:8 + dlc])))

    proc.terminate()
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()
    sock.close()

    results = []
    for vf_id, title, sig, exp1, exp2 in CHECKS:
        steps = []
        verdict = "pass"
        for i, exp in enumerate((exp1, exp2), start=1):
            if len(frames) >= i:
                got = int(frames[i - 1].get(sig, -999))
                ok = got == exp
                steps.append({"id": f"{vf_id}_vector{i}", "verdict": "pass" if ok else "fail",
                              "message": f"{sig} vector{i}: expected {exp}, got {got}"})
                if not ok:
                    verdict = "fail"
            else:
                steps.append({"id": f"{vf_id}_vector{i}", "verdict": "fail",
                              "message": "no CAN frame 0x244 (EVStatus) captured"})
                verdict = "fail"
        # VF-103 acceptance criterion also checks the reference model's plausibility rule
        if vf_id == "VF-103" and len(frames) >= 1:
            ev = EvStatus(range_km=int(frames[0]["ERange_km"]))
            plaus = ev.plausible(dead_reckoning_km=210)
            steps.append({"id": "VF-103_plausibility",
                          "verdict": "pass" if plaus else "fail",
                          "message": f"eRange {ev.range_km}km plausible vs 210km DTE +/-20%: {plaus}"})
            if not plaus:
                verdict = "fail"
        results.append({"name": f"{vf_id} {title}", "verdict": verdict,
                        "message": "", "steps": steps, "duration_s": 0.0})

    n_pass = sum(1 for r in results if r["verdict"] == "pass")
    for r in results:
        icon = "✓" if r["verdict"] == "pass" else "✗"
        print(f"  [{icon}] {r['name']}  ({r['verdict'].upper()})")
    print(f"\n  {n_pass}/{len(results)} passed")

    write_html_report(results, args.html, suite_name="EV / Battery Status (VF-103/104/105)")
    print(f"  HTML report: {args.html}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
