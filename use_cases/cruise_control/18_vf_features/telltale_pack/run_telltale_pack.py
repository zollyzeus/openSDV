#!/usr/bin/env python3
"""
run_telltale_pack.py — runs telltale_pack.can (a real CAPL script, openSDV's
own subset) against the real vcan0 bus, independently captures and DBC-decodes
the resulting CAN frames, and verdicts each VF requirement against them.

Mirrors use_cases/cruise_control/11_diaglib_tests/run_diaglib.py's role (a
short driver around a reusable report writer) but for CAN-signal VF tests:
the CAPL script performs the real signal injection, this driver performs
independent verification and emits the HTML report via
opensdv.testing.tfs_report (the same writer capl_tfs-style testcases use).

Usage:
    python3 run_telltale_pack.py [--channel vcan0] [--html report.html]
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "..", "..", "..", "..")
DBC_PATH = os.path.join(HERE, "..", "..", "02_network_db", "cruise_control.dbc")
SCRIPT = os.path.join(HERE, "telltale_pack.can")

sys.path.insert(0, PROJ)
import opensdv.core.can_io as can_io  # noqa: E402
import cantools  # noqa: E402
from opensdv.testing.tfs_report import write_html_report  # noqa: E402

# (VF_ID, title, bit, expected in vector1, expected in vector2)
CHECKS = [
    ("VF-016", "ABS Telltale",        "ABSFault",  1, 0),
    ("VF-017", "ESC Telltale",        "ESCActive", 0, 1),
    ("VF-024", "TPMS System Fault",   "TPMSFault", 1, 0),
    ("VF-026", "Hill Start Assist",   "HSAActive", 0, 1),
    ("VF-041", "Rear Fog Lamp",       "RearFog",   1, 0),
    ("VF-042", "Front Fog Lamp",      "FrontFog",  0, 1),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="vcan0")
    ap.add_argument("--html", default=os.path.join(HERE, "telltale_pack_report.html"))
    args = ap.parse_args()

    db = cantools.database.load_file(DBC_PATH)
    msg_def = db.get_message_by_frame_id(562)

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
        if can_id == 562:
            dlc = raw[4]
            data = raw[8:8 + dlc]
            frames.append(msg_def.decode(bytes(data)))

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
        if len(frames) >= 1:
            got1 = int(frames[0].get(sig, -1))
            ok1 = got1 == exp1
            steps.append({"id": f"{vf_id}_vector1", "verdict": "pass" if ok1 else "fail",
                          "message": f"{sig} vector1: expected {exp1}, got {got1}"})
            if not ok1:
                verdict = "fail"
        else:
            steps.append({"id": f"{vf_id}_vector1", "verdict": "fail",
                          "message": "no CAN frame 0x232 (TelltaleMask2) captured for vector 1"})
            verdict = "fail"
        if len(frames) >= 2:
            got2 = int(frames[1].get(sig, -1))
            ok2 = got2 == exp2
            steps.append({"id": f"{vf_id}_vector2", "verdict": "pass" if ok2 else "fail",
                          "message": f"{sig} vector2: expected {exp2}, got {got2}"})
            if not ok2:
                verdict = "fail"
        else:
            steps.append({"id": f"{vf_id}_vector2", "verdict": "fail",
                          "message": "no CAN frame 0x232 (TelltaleMask2) captured for vector 2"})
            verdict = "fail"
        results.append({"name": f"{vf_id} {title}", "verdict": verdict,
                        "message": "", "steps": steps, "duration_s": 0.0})

    n_pass = sum(1 for r in results if r["verdict"] == "pass")
    for r in results:
        icon = "✓" if r["verdict"] == "pass" else "✗"
        print(f"  [{icon}] {r['name']}  ({r['verdict'].upper()})")
    print(f"\n  {n_pass}/{len(results)} passed")

    write_html_report(results, args.html, suite_name="Expanded Tell-Tale Pack (VF-016/017/024/026/041/042)")
    print(f"  HTML report: {args.html}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
