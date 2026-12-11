"""Run all ISO/SAE 21434 security tests against the QNX SDP 8.0 CruiseControl ECU.

Usage::

    # With QNX ECU running in QEMU
    python3 run_security.py

    # Custom host/port
    QNX_ECU_HOST=192.168.1.100 QNX_ECU_DOIP_PORT=13400 python3 run_security.py

Saves security_tara_report.html in this directory.
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from opensdv.seclib import SecurityReport
from security_tests import (
    TC_SEC_001, TC_SEC_002, TC_SEC_003,
    TC_SEC_004, TC_SEC_005, TC_SEC_006,
    ECU_INFO,
)

HOST = os.environ.get("QNX_ECU_HOST", "localhost")
PORT = int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))

def main():
    print(f"\nopenSDV — ISO/SAE 21434 Security Test Suite")
    print(f"Target : {HOST}:{PORT} (DoIP)")
    print(f"Cases  : TC_SEC_001 … TC_SEC_006\n")

    report = SecurityReport("QNX ECU — ISO/SAE 21434 Security Audit", ECU_INFO)
    report.set_target(HOST, PORT)

    t0 = time.monotonic()
    report.run(
        TC_SEC_001, TC_SEC_002, TC_SEC_003,
        TC_SEC_004, TC_SEC_005, TC_SEC_006,
    )
    elapsed = time.monotonic() - t0

    # Console summary
    _ICONS = {"PASS": "✓", "FAIL": "✗", "ERROR": "⚠"}
    passed = failed = errored = 0
    for r in report.results:
        icon = _ICONS.get(r.verdict, "?")
        pad  = " " * max(0, 50 - len(r.tc_name))
        print(f"  {icon} {r.tc_id}  {r.tc_name}{pad}{r.verdict}  ({r.duration_ms:.0f} ms)")
        if r.verdict == "PASS":    passed  += 1
        elif r.verdict == "FAIL":  failed  += 1
        else:                       errored += 1

    total = passed + failed + errored
    print(f"\nResults: {passed} PASS  {failed} FAIL  {errored} ERROR  ({passed}/{total})  {elapsed:.1f}s total")

    out = os.path.join(os.path.dirname(__file__), "security_tara_report.html")
    report.save(out)
    print(f"Report : {out}\n")

    return 0 if (failed == 0 and errored == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
