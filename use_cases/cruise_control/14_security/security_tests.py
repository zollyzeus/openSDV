"""ISO/SAE 21434 UDS security test suite for the QNX SDP 8.0 CruiseControl ECU.

6 test cases covering TARA threats mapped to STRIDE categories:
  TC_SEC_001 — SecurityAccess response timing (Information Disclosure / timing side-channel)
  TC_SEC_002 — Seed randomness (Tampering / static-seed replay attack)
  TC_SEC_003 — Unauthenticated WriteDID rejection (Tampering / unauthorized parameter write)
  TC_SEC_004 — TesterPresent suppression (Repudiation / silent session extension)
  TC_SEC_005 — Session fence on RoutineControl (Elevation of Privilege / session bypass)
  TC_SEC_006 — Graceful timeout (Denial of Service / session crash on timeout)

Run with::

    python3 run_security.py

Or via pytest (requires a live QNX ECU in QEMU)::

    pytest security_tests.py -v
"""
import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from opensdv.seclib import SecurityTestCase, SecurityReport
from opensdv.diaglib import DiagSession


ECU_INFO = {
    "ECU":        "QNX SDP 8.0 CruiseControl",
    "Transport":  "DoIP TCP localhost:13400",
    "Standard":   "ISO/SAE 21434:2021 (TARA scope: OBD-II port, local CAN)",
    "UDS subset": "0x10/0x27/0x22/0x2E/0x31/0x3E",
}


class TC_SEC_001(SecurityTestCase):
    id          = "TC_SEC_001"
    name        = "SecurityAccess Response Timing"
    description = (
        "Seed response must arrive within 500 ms. Per ISO/SAE 21434, "
        "slow responses can leak key-space information through a timing side-channel."
    )
    tara = SecurityTestCase.TARA(
        threat="Timing side-channel on SecurityAccess seed response",
        stride="I",
        attack_vector="OBD-II port (local attacker)",
        damage_scenario="Seed timing leaks partial key-space → brute-force acceleration",
        defense="Assert response latency < 500 ms",
    )

    def run_steps(self, s: DiagSession) -> None:
        s.uds_raw("1003")  # extended session required for SA
        self.assert_sa_timing(s, level=1, min_ms=0, max_ms=500,
                              label="SA level-1 seed within 500 ms")


class TC_SEC_002(SecurityTestCase):
    id          = "TC_SEC_002"
    name        = "SecurityAccess Seed Randomness"
    description = (
        "Seeds must be non-zero and differ between consecutive requests. "
        "A static seed allows replay attacks to unlock the ECU without "
        "computing the correct key."
    )
    tara = SecurityTestCase.TARA(
        threat="Static or zero SecurityAccess seed enables replay attack",
        stride="T",
        attack_vector="OBD-II port — captured seed/key pair replayed",
        damage_scenario="Attacker unlocks ECU and gains write access to parameters",
        defense="Assert seeds are non-zero and differ between requests",
    )

    def run_steps(self, s: DiagSession) -> None:
        s.uds_raw("1003")  # extended session
        self.assert_seed_entropy(s, level=1, label="SA seeds are non-zero and unique")


class TC_SEC_003(SecurityTestCase):
    id          = "TC_SEC_003"
    name        = "Unauthenticated WriteDID Rejection"
    description = (
        "Without a prior SecurityAccess unlock, writing DID 0x0102 "
        "(CC target speed) must be rejected with NRC 0x33 "
        "(securityAccessDenied). This prevents parameter tampering "
        "from an unauthenticated tester."
    )
    tara = SecurityTestCase.TARA(
        threat="Unauthenticated write to safety-critical CC target speed parameter",
        stride="T",
        attack_vector="OBD-II port — raw WriteDID without SecurityAccess",
        damage_scenario="Attacker sets arbitrary target speed; CC activates dangerously",
        defense="ECU returns NRC 0x33 for write without prior SA",
    )

    def run_steps(self, s: DiagSession) -> None:
        s.uds_raw("1001")  # default session — no SA
        self.assert_write_denied_without_sa(
            s, did=0x0102, value_hex="0050",
            label="WriteDID 0x0102 without SA → NRC 0x33"
        )


class TC_SEC_004(SecurityTestCase):
    id          = "TC_SEC_004"
    name        = "TesterPresent Suppression"
    description = (
        "Sending TesterPresent with suppressPosRspMsgIndicationBit (0x80 sub-fn) "
        "must produce no response. If the ECU responds, it violates ISO 14229 "
        "and reveals active session state to network observers."
    )
    tara = SecurityTestCase.TARA(
        threat="TesterPresent response leaks active session state to bus observers",
        stride="R",
        attack_vector="CAN bus monitoring — passive observer",
        damage_scenario="Observer detects active programming session, infers attack window",
        defense="Assert no response to 0x3E 0x80 (suppressed positive response)",
    )

    def run_steps(self, s: DiagSession) -> None:
        import socket as _socket
        s.uds_raw("1003")  # extended session
        # Send 0x3E 0x80 — suppression bit set
        # We expect silence: set a short timeout and catch the timeout as PASS
        old_timeout = s._sock.gettimeout()
        s._sock.settimeout(0.5)
        t0 = __import__("time").monotonic()
        try:
            resp = s.uds_raw("3E80")
            # Got a response — this is a protocol violation
            msg = f"UNEXPECTED response: {resp.hex()} — ECU should be silent"
            verdict = "FAIL"
        except (_socket.timeout, TimeoutError):
            msg = "No response within 0.5 s — silent suppression ✓"
            verdict = "PASS"
        finally:
            s._sock.settimeout(old_timeout)
        from opensdv.diaglib import DiagStep
        self._steps.append(DiagStep(
            name="TesterPresent 0x3E 0x80 — no response",
            request_hex="3E80",
            response_hex="",
            verdict=verdict,
            message=msg,
            duration_ms=round((__import__("time").monotonic() - t0) * 1000, 1),
        ))
        if verdict == "FAIL":
            self._failed = True


class TC_SEC_005(SecurityTestCase):
    id          = "TC_SEC_005"
    name        = "Session Fence — RoutineControl"
    description = (
        "RoutineControl 0x0001 (CC enable/disable) must be gated behind "
        "extended session (0x03). In default session (0x01), the ECU must "
        "return NRC 0x22 (conditionsNotCorrect), preventing unauthorized "
        "CC manipulation."
    )
    tara = SecurityTestCase.TARA(
        threat="RoutineControl accessible in default session allows unauthorized CC toggle",
        stride="E",
        attack_vector="OBD-II port — attacker in default session",
        damage_scenario="Attacker enables/disables cruise control without session elevation",
        defense="Assert NRC 0x22 for RoutineControl in default session",
    )

    def run_steps(self, s: DiagSession) -> None:
        self.assert_session_fence(
            s, restricted_sid_hex="31010001FF",
            label="RoutineControl in default session → NRC 0x22 (conditionsNotCorrect)",
            expected_nrc=0x22,
        )


class TC_SEC_006(SecurityTestCase):
    id          = "TC_SEC_006"
    name        = "Graceful Session Timeout"
    description = (
        "After entering extended session without sending TesterPresent for "
        "6 seconds, the ECU must automatically revert to default session. "
        "It must not crash or hang — subsequent requests must be answered "
        "normally. This prevents DoS via abandoned extended sessions."
    )
    tara = SecurityTestCase.TARA(
        threat="Abandoned extended session causes ECU hang or crash (DoS)",
        stride="D",
        attack_vector="OBD-II port — attacker opens session then goes silent",
        damage_scenario="ECU hangs in extended session, diagnostics unavailable to legitimate tester",
        defense="Assert ECU responds normally after 6-second session gap",
    )

    def run_steps(self, s: DiagSession) -> None:
        self.assert_positive(s, "1003", label="Enter extended session")
        self.step_info("Waiting 6 s without TesterPresent",
                       "Simulating abandoned session — no keep-alive sent for 6 seconds")
        time.sleep(6)
        # After timeout, ECU should revert to default session and respond
        self.assert_positive(s, "1001", label="ECU responds after 6 s timeout — default session")
        self.assert_did_uint16(s, 0x0101, (0, 300),
                               label="DID 0x0101 readable after session timeout")


# ── pytest entry points ───────────────────────────────────────────────────────

def _run_tc(cls):
    import pytest
    report = SecurityReport("QNX ECU Security — single test", ECU_INFO)
    report.run(cls)
    r = report.results[0]
    if r.verdict == "ERROR" and "refused" in r.error.lower():
        pytest.skip(f"QNX ECU not reachable: {r.error}")
    assert r.verdict == "PASS", f"{r.tc_id} {r.verdict}: {r.error or [s.message for s in r.steps if s.verdict == 'FAIL']}"


def test_tc_001(): _run_tc(TC_SEC_001)
def test_tc_002(): _run_tc(TC_SEC_002)
def test_tc_003(): _run_tc(TC_SEC_003)
def test_tc_004(): _run_tc(TC_SEC_004)
def test_tc_005(): _run_tc(TC_SEC_005)
def test_tc_006(): _run_tc(TC_SEC_006)
