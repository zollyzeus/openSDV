#!/usr/bin/env python3
"""
run_hvac.py — runs hvac.can (real CAPL) against vcan0, independently
verifies the decoded HVACStatus (CAN 590) signals for VF-130 (temp setpoint),
VF-131 (fan speed), VF-132 (A/C state), VF-133 (ambient temperature —
AmbientTemp_C, DLC>=3 extension), and emits an HTML test report.
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "..", "..", "..", "..")
DBC_PATH = os.path.join(HERE, "..", "..", "02_network_db", "cruise_control.dbc")
SCRIPT = os.path.join(HERE, "hvac.can")

sys.path.insert(0, PROJ)
import opensdv.core.can_io as can_io  # noqa: E402
import cantools  # noqa: E402
from opensdv.testing.tfs_report import write_html_report  # noqa: E402

CHECKS = [
    ("VF-130", "HVAC Temp Setpoint",   "HvacSetpoint_C", 22, 18),
    ("VF-131", "HVAC Fan Speed",        "HvacFanSpeed",   3,  1),
    ("VF-132", "HVAC AC State",         "HvacAcOn",       1,  0),
    ("VF-133", "Ambient Temperature",   "AmbientTemp_C",  26, 32),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="vcan0")
    ap.add_argument("--html", default=os.path.join(HERE, "hvac_report.html"))
    args = ap.parse_args()

    db = cantools.database.load_file(DBC_PATH)
    msg_def = db.get_message_by_frame_id(590)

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
        if can_id == 590:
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
                              "message": "no CAN frame 0x24E (HVACStatus) captured"})
                verdict = "fail"
        results.append({"name": f"{vf_id} {title}", "verdict": verdict,
                        "message": "", "steps": steps, "duration_s": 0.0})

    n_pass = sum(1 for r in results if r["verdict"] == "pass")
    for r in results:
        icon = "✓" if r["verdict"] == "pass" else "✗"
        print(f"  [{icon}] {r['name']}  ({r['verdict'].upper()})")
    print(f"\n  {n_pass}/{len(results)} passed")

    write_html_report(results, args.html, suite_name="HVAC / Climate Control (VF-130/131/132/133)")
    print(f"  HTML report: {args.html}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
