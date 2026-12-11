#!/usr/bin/env python3
"""
run_tc_cc_006_standalone.py — Run TC_CC_006 (AI-generated speed-ramp test)
directly against the QNX ECU without an MCP session or Claude subscription.

This is the codelab Step 5 fallback for judges or developers who do not have
the openSDV MCP server configured. It runs the same test case that Claude
generates live in the demo, using the openSDV DiagLib framework directly.

Prerequisites:
  - QNX QEMU running (./QNX/images/qemu-x86/run_qnx_qemu.sh --console --bg)
  - openSDV venv active  (source venv/bin/activate)

Usage:
  cd openSDV
  python3 use_cases/cruise_control/12_codelab/run_tc_cc_006_standalone.py
  python3 ... --host localhost --doip-port 13400 --someip-port 30500
"""
import argparse
import os
import socket
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)

from opensdv.diaglib import DiagTestCase, DiagSession, DiagReport


class TC_CC_006(DiagTestCase):
    """Speed-ramp verification — AI-generated test case.

    Checks that the QNX ECU raises vehicle speed by at least 5 km/h within
    2 seconds of the CC target being set above the current speed, by watching
    live SOME/IP UDP packets from the ECU.
    """
    id          = "TC_CC_006"
    name        = "Speed Ramp Verification (AI-generated)"
    description = (
        "Speed must increase ≥5 km/h within 2 s of raising the CC target "
        "above current speed.  Verified over SOME/IP UDP :30500."
    )

    def __init__(self, someip_port: int = 30500):
        super().__init__()
        self._someip_port = someip_port

    def run_steps(self, s: DiagSession):
        # 1. Read baseline speed
        v0 = self.assert_did_uint16(s, 0x0101, (0, 250), "Read initial speed")

        # 2. Enter extended session + SecurityAccess — required for WDBI + RC
        self.assert_positive(s, "10 03", "Enter extended session")
        if not s.security_unlock():
            self._failed = True
            self.step_info("SecurityAccess", "FAIL — could not unlock (seed/key mismatch?)")
            return

        # 3. Set CC target 20 km/h above current speed (capped at 200)
        target = min(v0 + 20, 200)
        self.assert_positive(
            s,
            f"2E 01 02 {target >> 8:02X} {target & 0xFF:02X}",
            f"Set CC target {target} km/h"
        )

        # 4. Enable CC via RoutineControl
        self.assert_positive(s, "31 01 00 01", "Enable CC (RoutineControl 0x0001)")

        # 5. Watch SOME/IP for speed ramp within 2 s
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sk.settimeout(0.15)
        sk.bind(("0.0.0.0", self._someip_port))

        speeds = []
        deadline = time.time() + 2.0
        while time.time() < deadline:
            try:
                d, _ = sk.recvfrom(256)
                if len(d) >= 18:
                    spd = struct.unpack(">H", d[16:18])[0]
                    speeds.append(spd)
            except socket.timeout:
                pass
        sk.close()

        v1    = max(speeds) if speeds else v0
        delta = v1 - v0
        self.step_info("Speed ramp", f"{v0} → {v1} km/h  Δ={delta} km/h")
        if delta < 5:
            self._failed = True

        # 6. Cleanup — disable CC
        self.assert_positive(s, "31 02 00 01", "Disable CC (cleanup)")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Run TC_CC_006 speed-ramp test against the QNX ECU (no MCP required)")
    ap.add_argument("--host",        default="localhost")
    ap.add_argument("--doip-port",   type=int, default=13400)
    ap.add_argument("--someip-port", type=int, default=30500)
    args = ap.parse_args()

    print(f"\nopenSDV — TC_CC_006 Standalone Runner")
    print(f"QNX ECU:  {args.host}:{args.doip_port} (DoIP TCP)")
    print(f"SOME/IP:  {args.host}:{args.someip_port} (UDP)\n")

    tc = TC_CC_006(someip_port=args.someip_port)
    report = DiagReport("TC_CC_006 Standalone", {})
    report.run(tc, host=args.host, port=args.doip_port)

    result = report.results[0]
    verdict_color = "\033[32m" if result.verdict == "PASS" else "\033[31m"
    reset = "\033[0m"
    print(f"\n  {result.tc_id}: {verdict_color}{result.verdict}{reset}  "
          f"({result.duration_ms:.0f} ms)\n")
    for step in result.steps:
        sym = "✓" if step.verdict == "PASS" else "✗"
        print(f"  [{sym}] {step.name}: {step.message}")

    sys.exit(0 if result.verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
