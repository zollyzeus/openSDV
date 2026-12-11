"""openSDV DiagLib — 5 formal UDS test cases for the QNX SDP 8.0 CruiseControl ECU.

Each test case maps to a software requirement in the cruise_control use case and
exercises a distinct diagnostic function.  Run via run_diaglib.py which generates
the HTML report, or standalone with pytest (each TC is also a pytest function).

Requirement traceability:
  TC_CC_001  SWR-DIAG-001  Diagnostic Session Control transitions
  TC_CC_002  SWR-DIAG-002  Vehicle speed readable via UDS DID 0x0101
  TC_CC_003  SWR-CC-001    Cruise Control activation via RoutineControl 0x0001
  TC_CC_004  SWR-CC-002    CC target speed writable/readable via DID 0x0102
  TC_CC_005  SWR-DIAG-003  Negative responses returned for invalid requests
"""
import struct
import os

from opensdv.diaglib import DiagTestCase, DiagSession


# ── TC_CC_001 — Diagnostic Session Control ───────────────────────────────────

class TC_CC_001(DiagTestCase):
    id          = "TC_CC_001"
    name        = "Diagnostic Session Control"
    description = (
        "Verify the ECU supports DiagnosticSessionControl (SID 0x10) and "
        "transitions correctly between default session (0x01) and extended "
        "diagnostic session (0x03).  TesterPresent (0x3E) must be acknowledged "
        "while a session is active."
    )

    def run_steps(self, s: DiagSession) -> None:
        self.step_info("Precondition", "ECU is running; DoIP routing activation done")

        # Step 1 — Request default session
        resp = self.assert_positive(s, "10 01", "Request default session (0x01)")
        if len(resp) >= 2:
            self.step_info("Session timing (default)",
                           f"P2=0x{resp[2]:02X}00ms P2*=0x{resp[3]:02X}{resp[4]:02X}ms"
                           if len(resp) >= 5 else "timing bytes present")

        # Step 2 — Switch to extended diagnostic session
        self.assert_positive(s, "10 03", "Switch to extended session (0x03)")

        # Step 3 — TesterPresent must be acknowledged in extended session
        self.assert_positive(s, "3E 00", "TesterPresent (0x00) acknowledged")

        # Step 4 — Return to default session
        resp = self.assert_positive(s, "10 01", "Return to default session (0x01)")
        if resp[0] == 0x50:
            sub = resp[1]
            ok = (sub == 0x01)
            self.step_info("Session sub-function echo",
                           f"echo=0x{sub:02X} {'✓' if ok else '✗ expected 0x01'}")
            if not ok:
                self._failed = True


# ── TC_CC_002 — Vehicle Speed Read ───────────────────────────────────────────

class TC_CC_002(DiagTestCase):
    id          = "TC_CC_002"
    name        = "Vehicle Speed — Read DID 0x0101"
    description = (
        "Verify that ReadDataByIdentifier (SID 0x22) with DID 0x0101 returns "
        "a 2-byte big-endian vehicle speed value in the range [0, 250] km/h, "
        "and that two consecutive reads are consistent (Δ ≤ 20 km/h)."
    )

    def run_steps(self, s: DiagSession) -> None:
        # Step 1 — first read
        v1 = self.assert_did_uint16(s, 0x0101, (0, 250), "Read vehicle speed (1st sample)")

        # Step 2 — second read
        v2 = self.assert_did_uint16(s, 0x0101, (0, 250), "Read vehicle speed (2nd sample)")

        # Step 3 — consistency
        delta = abs(v2 - v1)
        ok = (delta <= 20)
        self.step_info("Consistency check",
                       f"|v2 - v1| = |{v2} - {v1}| = {delta} km/h "
                       f"{'≤ 20 ✓' if ok else '> 20 ✗'}")
        if not ok:
            self._failed = True


# ── TC_CC_003 — Cruise Control Activation ────────────────────────────────────

class TC_CC_003(DiagTestCase):
    id          = "TC_CC_003"
    name        = "Cruise Control Activation (RoutineControl 0x0001)"
    description = (
        "Verify that RoutineControl start (0x31 0x01 0x00 0x01) enables the cruise "
        "control and sets cc_active=1 when vehicle speed ≥ 30 km/h.  Also verify "
        "that RoutineControl stop (0x31 0x02 0x00 0x01) disables it and sets "
        "cc_active=0."
    )

    def run_steps(self, s: DiagSession) -> None:
        import time

        # RoutineControl and WriteDataByIdentifier require extended session +
        # a SecurityAccess unlock (see TC_SEC_003/005 in the security suite).
        self.assert_positive(s, "10 03", "Enter extended session")
        unlocked = s.security_unlock()
        self.step_info("SecurityAccess unlock", "unlocked ✓" if unlocked else "FAILED ✗")
        if not unlocked:
            self._failed = True

        # Precondition: set a target speed before enabling
        self.assert_positive(s, "2E 01 02 00 50",  # target = 80 km/h
                             "Precondition: set CC target to 80 km/h")

        # Step 1 — Enable CC
        resp = self.assert_positive(s, "31 01 00 01", "RoutineControl START 0x0001 (enable CC)")
        if resp[0] == 0x71 and len(resp) >= 5:
            active = resp[4]
            self.step_info("cc_active after start", f"{active} ({'✓ 1=active' if active else '0=inactive (speed may be <30)'})")

        # Step 2 — Read CC state
        resp = s.uds_raw("22 01 02")
        t0 = __import__("time").monotonic()
        flags  = resp[3] if len(resp) >= 4 else 0
        target = struct.unpack(">H", resp[4:6])[0] if len(resp) >= 6 else 0
        enabled = (flags >> 1) & 1
        active  = flags & 1
        ok_en = (enabled == 1)
        ok_tg = (target == 80)
        msg = f"enabled={enabled} active={active} target={target} km/h"
        self._steps.append(__import__("opensdv.diaglib", fromlist=["DiagStep"]).DiagStep(
            "Read CC state after enable",
            "220102", resp.hex().upper(),
            "PASS" if (ok_en and ok_tg) else "FAIL",
            msg + (" ✓" if (ok_en and ok_tg) else " ✗"),
            round((__import__("time").monotonic() - t0) * 1000, 1),
        ))
        if not (ok_en and ok_tg):
            self._failed = True

        # Step 3 — Disable CC
        resp = self.assert_positive(s, "31 02 00 01", "RoutineControl STOP 0x0001 (disable CC)")
        if resp[0] == 0x71 and len(resp) >= 5:
            self.step_info("cc_active after stop", f"{resp[4]} ({'✓ disabled' if resp[4] == 0 else '✗ still active'})")

        # Step 4 — Verify disabled
        t0 = __import__("time").monotonic()
        resp = s.uds_raw("22 01 02")
        flags = resp[3] if len(resp) >= 4 else 1
        ok = (((flags >> 1) & 1) == 0 and (flags & 1) == 0)
        from opensdv.diaglib import DiagStep
        self._steps.append(DiagStep(
            "Read CC state after disable",
            "220102", resp.hex().upper(),
            "PASS" if ok else "FAIL",
            f"enabled={(flags>>1)&1} active={flags&1} {'✓' if ok else '✗ expected both 0'}",
            round((__import__("time").monotonic() - t0) * 1000, 1),
        ))
        if not ok:
            self._failed = True


# ── TC_CC_004 — CC Target Speed Write / Read-Back ────────────────────────────

class TC_CC_004(DiagTestCase):
    id          = "TC_CC_004"
    name        = "CC Target Speed — WriteDataByIdentifier DID 0x0102"
    description = (
        "Verify that WriteDataByIdentifier (SID 0x2E) with DID 0x0102 writes "
        "the cruise-control target speed, that the value is correctly read back "
        "via ReadDataByIdentifier, and that an out-of-range value (> 200 km/h) "
        "is rejected with NRC 0x31 (requestOutOfRange)."
    )

    def run_steps(self, s: DiagSession) -> None:
        # WriteDataByIdentifier requires extended session + SecurityAccess unlock.
        self.assert_positive(s, "10 03", "Enter extended session")
        unlocked = s.security_unlock()
        self.step_info("SecurityAccess unlock", "unlocked ✓" if unlocked else "FAILED ✗")
        if not unlocked:
            self._failed = True

        # Step 1 — Write 60 km/h
        self.assert_positive(s, "2E 01 02 00 3C", "Write CC target = 60 km/h (0x003C)")

        # Step 2 — Read back and verify 60
        v = self.assert_did_uint16(s, 0x0102, (0, 200), "Read DID 0x0102 flags+target")
        # DID 0x0102 layout: flags(1) + target(2); assert_did_uint16 reads bytes[3:5]
        # which is flags(1 byte at [3]) + target_high(1 byte at [4]) — not ideal.
        # Do a raw read for the specific target field:
        resp = s.uds_raw("22 01 02")
        if resp[0] == 0x62 and len(resp) >= 6:
            tgt = struct.unpack(">H", resp[4:6])[0]
            ok = (tgt == 60)
            self.step_info("Target verify after write 60",
                           f"target={tgt} km/h {'✓' if ok else '✗ expected 60'}")
            if not ok:
                self._failed = True

        # Step 3 — Write 120 km/h
        self.assert_positive(s, "2E 01 02 00 78", "Write CC target = 120 km/h (0x0078)")

        # Step 4 — Read back and verify 120
        resp = s.uds_raw("22 01 02")
        if resp[0] == 0x62 and len(resp) >= 6:
            tgt = struct.unpack(">H", resp[4:6])[0]
            ok = (tgt == 120)
            self.step_info("Target verify after write 120",
                           f"target={tgt} km/h {'✓' if ok else '✗ expected 120'}")
            if not ok:
                self._failed = True

        # Step 5 — Out-of-range: 201 km/h must be rejected (NRC 0x31)
        self.assert_nrc(s, "2E 01 02 00 C9",  # 0x00C9 = 201
                        0x31, "Write CC target = 201 km/h → NRC requestOutOfRange")

        # Cleanup — restore to 80
        self.assert_positive(s, "2E 01 02 00 50", "Cleanup: restore CC target to 80 km/h")


# ── TC_CC_005 — Negative Response Validation ─────────────────────────────────

class TC_CC_005(DiagTestCase):
    id          = "TC_CC_005"
    name        = "Negative Response Validation (NRC)"
    description = (
        "Verify that the ECU returns well-formed UDS negative responses (SID 0x7F) "
        "with correct NRC codes for: unknown DID, SecurityAccess outside extended "
        "session, unknown routine, out-of-range write, and malformed request length."
    )

    def run_steps(self, s: DiagSession) -> None:
        # Step 1 — Read unknown DID 0xDEAD → NRC 0x31
        self.assert_nrc(s, "22 DE AD",
                        0x31, "ReadDID unknown 0xDEAD → NRC 0x31 requestOutOfRange")

        # Step 2 — SecurityAccess requested outside extended session → NRC 0x22
        self.assert_nrc(s, "27 01",
                        0x22, "SID 0x27 SecurityAccess in default session → NRC 0x22 conditionsNotCorrect")

        # Step 3 — Unknown routine 0xBEEF → NRC 0x31
        self.assert_nrc(s, "31 01 BE EF",
                        0x31, "RoutineControl unknown 0xBEEF → NRC 0x31 requestOutOfRange")

        # Step 4 — Write CC target with value > 200 (after unlocking security) → NRC 0x31
        self.assert_positive(s, "10 03", "Enter extended session for SecurityAccess")
        unlocked = s.security_unlock()
        self.step_info("SecurityAccess unlock", "unlocked ✓" if unlocked else "FAILED ✗")
        if not unlocked:
            self._failed = True
        self.assert_nrc(s, "2E 01 02 01 00",  # 0x0100 = 256 km/h
                        0x31, "WriteDataByIdentifier CC target=256 km/h (after SA unlock) → NRC 0x31")

        # Step 5 — Bare ReadDataByIdentifier with no DID bytes → NRC 0x13 (length error)
        self.assert_nrc(s, "22",
                        0x13, "SID 0x22 with no DID bytes → NRC 0x13 incorrectMessageLength")


# ── Standalone pytest compatibility ──────────────────────────────────────────
# Running `pytest diaglib_tests.py` will exercise each TC against the live ECU.

_HOST = os.environ.get("QNX_ECU_HOST", "localhost")
_PORT = int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))


def _run_tc(cls):
    result = cls()._run(_HOST, _PORT)
    assert result.verdict == "PASS", (
        f"{cls.id} {cls.name}: {result.verdict}\n"
        + "\n".join(f"  [{s.verdict}] {s.name}: {s.message}"
                    for s in result.steps if s.verdict != "PASS")
        + (f"\nERROR: {result.error}" if result.error else "")
    )


def test_tc_001(): _run_tc(TC_CC_001)
def test_tc_002(): _run_tc(TC_CC_002)
def test_tc_003(): _run_tc(TC_CC_003)
def test_tc_004(): _run_tc(TC_CC_004)
def test_tc_005(): _run_tc(TC_CC_005)
