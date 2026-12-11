"""openSDV SecLib — ISO/SAE 21434-aligned UDS security test framework.

[SW-OS-004: UDS security tests covering STRIDE categories with a TARA HTML report]

Extends DiagLib with security-specific assertions and a TARA-mapped HTML report.

Usage::

    from opensdv.seclib import SecurityTestCase, SecurityReport

    class TC_SEC_001(SecurityTestCase):
        id          = "TC_SEC_001"
        name        = "SecurityAccess Response Timing"
        description = "..."
        tara        = SecurityTestCase.TARA(
            threat="Timing side-channel on SecurityAccess seed",
            stride="I",
            attack_vector="OBD-II port",
            damage_scenario="Seed timing leaks key space",
            defense="Response time < 500 ms",
        )

        def run_steps(self, s) -> None:
            self.assert_sa_timing(s, level=1, min_ms=0, max_ms=500,
                                  label="SA seed response within 500 ms")

    report = SecurityReport("QNX ECU — CruiseControl Security Audit", ecu_meta)
    report.run(TC_SEC_001, ...)
    report.save("security_tara_report.html")
"""
import html as _html
import struct
import time
from dataclasses import dataclass, field
from typing import Optional

from opensdv.diaglib import (
    DiagSession, DiagTestCase, DiagReport, DiagResult, DiagStep, _NRC, _e
)

# STRIDE letter → full name
_STRIDE = {
    "S": "Spoofing",
    "T": "Tampering",
    "R": "Repudiation",
    "I": "Information Disclosure",
    "D": "Denial of Service",
    "E": "Elevation of Privilege",
}


class SecurityTestCase(DiagTestCase):
    """Base class for ISO/SAE 21434-aligned UDS security test cases.

    Subclasses should set the `tara` class attribute with a TARA instance
    to have their threat mapped in the SecurityReport TARA summary table.
    """

    @dataclass
    class TARA:
        threat:           str
        stride:           str   # single letter: S/T/R/I/D/E
        attack_vector:    str
        damage_scenario:  str
        defense:          str

    tara: Optional["SecurityTestCase.TARA"] = None

    # ── security-specific assertion helpers ──────────────────────────────

    def assert_sa_timing(self, s: DiagSession, level: int,
                         min_ms: float, max_ms: float, label: str) -> bytes:
        """Request SecurityAccess seed; assert round-trip is within [min_ms, max_ms]."""
        req_hex = f"27{level:02X}"
        t0 = time.monotonic()
        resp = s.uds_raw(req_hex)
        elapsed = (time.monotonic() - t0) * 1000
        exp_sid = 0x67
        ok_resp = bool(resp) and resp[0] == exp_sid
        ok_time = min_ms <= elapsed <= max_ms
        ok = ok_resp and ok_time
        msg = (
            f"positive 0x{resp[0]:02X}, {elapsed:.1f} ms (limit {min_ms}–{max_ms} ms) {'✓' if ok else '✗'}"
            if ok_resp
            else f"expected SID 0x67, got {resp.hex() or '(empty)'}"
        )
        self._record(label, req_hex, resp, "PASS" if ok else "FAIL", msg, t0)
        return resp

    def assert_seed_entropy(self, s: DiagSession, level: int, label: str) -> bool:
        """Request seed twice; assert both are non-zero and different (non-static seed)."""
        req_hex = f"27{level:02X}"
        t0 = time.monotonic()
        r1 = s.uds_raw(req_hex)
        # Must ack / re-enter session between SA requests on most ECUs
        s.uds_raw("1003")  # extended session keep-alive
        r2 = s.uds_raw(req_hex)
        ok1 = bool(r1) and r1[0] == 0x67 and len(r1) >= 3
        ok2 = bool(r2) and r2[0] == 0x67 and len(r2) >= 3
        seed1 = r1[1:] if ok1 else b""
        seed2 = r2[1:] if ok2 else b""
        non_zero = seed1 != b"\x00" * len(seed1) and bool(seed1)
        differs  = seed1 != seed2
        ok = ok1 and ok2 and non_zero and differs
        msg = (
            f"seed1={seed1.hex()}, seed2={seed2.hex()} — "
            f"{'non-zero ✓' if non_zero else 'STATIC ZERO SEED ✗'}, "
            f"{'differs ✓' if differs else 'STATIC SEED ✗'}"
        )
        self._record(label, req_hex, r2, "PASS" if ok else "FAIL", msg, t0)
        return ok

    def assert_write_denied_without_sa(self, s: DiagSession, did: int,
                                        value_hex: str, label: str) -> bytes:
        """Attempt WriteDID without prior SecurityAccess; assert NRC 0x33 (securityAccessDenied)."""
        req_hex = f"2E{did:04X}{value_hex.replace(' ', '')}"
        t0 = time.monotonic()
        resp = s.uds_raw(req_hex)
        ok = (len(resp) >= 3 and resp[0] == 0x7F and resp[2] == 0x33)
        nrc_name = _NRC.get(resp[2], f"0x{resp[2]:02X}") if len(resp) >= 3 else "?"
        msg = (
            f"NRC 0x33 (securityAccessDenied) ✓"
            if ok
            else f"expected NRC 0x33, got {resp.hex() or '(empty)'} ({nrc_name})"
        )
        self._record(label, req_hex, resp, "PASS" if ok else "FAIL", msg, t0)
        return resp

    def assert_session_fence(self, s: DiagSession, restricted_sid_hex: str,
                              label: str, expected_nrc: int = 0x22) -> bytes:
        """In default session, send a service that requires extended session; assert NRC."""
        s.uds_raw("1001")  # ensure default session
        t0 = time.monotonic()
        resp = s.uds_raw(restricted_sid_hex.replace(" ", ""))
        ok = (len(resp) >= 3 and resp[0] == 0x7F and resp[2] == expected_nrc)
        nrc_name = _NRC.get(expected_nrc, f"0x{expected_nrc:02X}")
        msg = (
            f"NRC {nrc_name} (session fence) ✓"
            if ok
            else f"expected NRC 0x{expected_nrc:02X} ({nrc_name}), got {resp.hex() or '(empty)'}"
        )
        self._record(label, restricted_sid_hex, resp, "PASS" if ok else "FAIL", msg, t0)
        return resp


# ── Security Report ──────────────────────────────────────────────────────────

class SecurityReport(DiagReport):
    """DiagReport subclass that prepends a TARA threat-mapping table to the HTML output."""

    def __init__(self, title: str, ecu_info: dict = None):
        super().__init__(title, ecu_info)

    def to_html(self) -> str:
        base = super().to_html()
        tara_block = self._render_tara_table()
        # Inject TARA section after the progress bar / before ECU info
        marker = '<div class="section">'
        return base.replace(marker, tara_block + "\n" + marker, 1)

    def _render_tara_table(self) -> str:
        rows = []
        for r in self.results:
            # Find the matching test case class to retrieve tara metadata
            tara = None
            # We stored results with tc_id; look for TARA on the class if available
            tara = getattr(r, "_tara", None)
            verdict_badge = (
                f'<span class="badge badge-{r.verdict}">{r.verdict}</span>'
            )
            stride_full = _STRIDE.get(tara.stride, tara.stride) if tara else "—"
            rows.append(
                f"<tr>"
                f'<td class="tc-id">{_e(r.tc_id)}</td>'
                f'<td>{_e(tara.threat if tara else "—")}</td>'
                f'<td style="white-space:nowrap"><span class="stride-badge stride-{tara.stride if tara else "X"}">'
                f'{_e(tara.stride if tara else "—")}</span> {_e(stride_full)}</td>'
                f'<td>{_e(tara.attack_vector if tara else "—")}</td>'
                f'<td>{_e(tara.defense if tara else "—")}</td>'
                f'<td>{verdict_badge}</td>'
                f"</tr>"
            )
        rows_html = "\n".join(rows)
        return f"""
<style>
.tara-section {{
  padding: 0 32px 28px;
}}
.tara-section h2 {{
  font-size: 13px; font-weight: 600; text-transform: uppercase; letter-spacing: .08em;
  color: var(--fg2); margin-bottom: 12px;
}}
.tara-intro {{
  font-size: 13px; color: var(--fg3); margin-bottom: 14px;
  border-left: 3px solid var(--accent); padding-left: 12px;
}}
.tara-table {{
  width: 100%; border-collapse: collapse; font-size: 13px;
}}
.tara-table th {{
  text-align: left; padding: 7px 12px; font-size: 11px; font-weight: 600;
  letter-spacing: .06em; text-transform: uppercase; color: var(--fg3);
  background: var(--bg3); border-bottom: 2px solid var(--border);
}}
.tara-table td {{
  padding: 8px 12px; border-bottom: 1px solid var(--border); vertical-align: top;
}}
.tara-table tr:hover td {{ background: var(--bg3); }}
.stride-badge {{
  display: inline-block; width: 18px; height: 18px; border-radius: 3px;
  text-align: center; line-height: 18px; font-size: 10px; font-weight: 700;
  margin-right: 4px;
}}
.stride-S {{ background: #3b1f4f; color: #c084fc; }}
.stride-T {{ background: #2d1700; color: #f59e0b; }}
.stride-R {{ background: #1a2d1a; color: #4ade80; }}
.stride-I {{ background: #0f2340; color: #60a5fa; }}
.stride-D {{ background: #2d0a0a; color: #ef4444; }}
.stride-E {{ background: #1f1a00; color: #fbbf24; }}
.stride-X {{ background: var(--bg3); color: var(--fg3); }}
</style>
<div class="tara-section">
  <h2>ISO/SAE 21434 TARA — Threat Summary</h2>
  <p class="tara-intro">
    Threat Analysis and Risk Assessment mapping UDS diagnostic test results to
    cybersecurity threats per ISO/SAE 21434. STRIDE categories:
    <strong>S</strong>poofing · <strong>T</strong>ampering · <strong>R</strong>epudiation ·
    <strong>I</strong>nformation Disclosure · <strong>D</strong>enial of Service ·
    <strong>E</strong>levation of Privilege
  </p>
  <table class="tara-table">
    <thead>
      <tr>
        <th>Test ID</th>
        <th>Threat</th>
        <th>STRIDE</th>
        <th>Attack Vector</th>
        <th>Defense Mechanism</th>
        <th>Verdict</th>
      </tr>
    </thead>
    <tbody>
{rows_html}
    </tbody>
  </table>
</div>"""

    def run(self, *tc_classes) -> None:
        """Run each test case and attach TARA metadata to results."""
        for cls in tc_classes:
            tc = cls()
            result = tc._run(self._host, self._port)
            # Attach tara metadata from the class
            result._tara = getattr(cls, "tara", None)
            self.results.append(result)
