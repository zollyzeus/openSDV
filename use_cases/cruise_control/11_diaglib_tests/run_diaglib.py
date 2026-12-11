#!/usr/bin/env python3
"""Run the 5 DiagLib test cases against the QNX SDP 8.0 ECU and generate an HTML report.

Usage:
    python3 run_diaglib.py                       # saves diaglib_report.html in this dir
    python3 run_diaglib.py --out /path/to/report.html
    QNX_ECU_HOST=192.168.1.5 python3 run_diaglib.py

The report is a self-contained HTML file — open it in any browser.
"""
import argparse
import os
import sys
import time

# Allow running from the use_cases tree without installing the package
_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
if _root not in sys.path:
    sys.path.insert(0, _root)

from opensdv.diaglib import DiagReport
from diaglib_tests import TC_CC_001, TC_CC_002, TC_CC_003, TC_CC_004, TC_CC_005


def main():
    ap = argparse.ArgumentParser(description="Run openSDV DiagLib test suite")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "diaglib_report.html"),
                    help="Output HTML report path (default: diaglib_report.html)")
    ap.add_argument("--host", default=os.environ.get("QNX_ECU_HOST", "localhost"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("QNX_ECU_DOIP_PORT", "13400")))
    args = ap.parse_args()

    ecu_info = {
        "ECU":          "QNX SDP 8.0 — CruiseControl (x86_64)",
        "Host":         f"{args.host}:{args.port} (DoIP TCP)",
        "SOME/IP":      f"{args.host}:{os.environ.get('QNX_ECU_SOMEIP_PORT', '30500')} (UDP)",
        "Platform":     "QEMU TCG x86_64",
        "Tester addr":  "0x0E80",
        "ECU addr":     "0x0001",
        "Protocols":    "ISO 14229 UDS · ISO 13400-2 DoIP · SOME/IP",
        "Run time":     time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
    }

    report = DiagReport("QNX CruiseControl ECU — Diagnostic Test Report", ecu_info)
    report.set_target(args.host, args.port)

    print(f"openSDV DiagLib — running 5 test cases against {args.host}:{args.port}")
    print()

    t0 = time.monotonic()
    report.run(TC_CC_001, TC_CC_002, TC_CC_003, TC_CC_004, TC_CC_005)
    elapsed = time.monotonic() - t0

    # Console summary
    passed = failed = errored = 0
    for r in report.results:
        icon = "✓" if r.verdict == "PASS" else ("✗" if r.verdict == "FAIL" else "!")
        print(f"  {icon} {r.tc_id}  {r.tc_name:<46}  {r.verdict}  ({r.duration_ms:.0f} ms)")
        if r.verdict == "PASS":    passed  += 1
        elif r.verdict == "FAIL":  failed  += 1
        else:                      errored += 1
        if r.error:
            print(f"       ERROR: {r.error}")
        for s in r.steps:
            if s.verdict == "FAIL":
                print(f"       ✗ {s.name}: {s.message}")

    print()
    print(f"Results: {passed} PASS  {failed} FAIL  {errored} ERROR  "
          f"({passed}/{passed+failed+errored})  {elapsed:.1f}s total")
    print()

    report.save(args.out)
    print(f"Report saved: {args.out}")

    sys.exit(0 if (failed == 0 and errored == 0) else 1)


if __name__ == "__main__":
    main()
