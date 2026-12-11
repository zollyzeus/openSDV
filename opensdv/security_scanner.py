"""openSDV SecurityScanner — ISO/SAE 21434-aligned UDS security test module.

Bridges live DoIP/UDS testing against a QNX ECU with ISO/SAE 21434 Threat Analysis
and Risk Assessment (TARA) categories, filling a gap that existing tools cannot:

  - AutoTARA / QuickTARA  → TARA workflows only, no ECU connectivity
  - ECUInjector            → ECU testing only, no TARA mapping
  - openSDV SecurityScanner → both: execute tests AND map findings to TARA

Market context: Cybellum / Argus / Thales charge $50k+/yr for similar tooling.
Commercial tools (Black Duck Defensics) handle SOME/IP fuzzing but not UDS/DoIP TARA.

Usage::

    from opensdv.security_scanner import SecurityReport
    from use_cases.cruise_control.some_security_tests import *

    report = SecurityReport("QNX CruiseControl ECU", ecu_meta)
    report.run(TC_SEC_001, TC_SEC_002, TC_SEC_003, TC_SEC_004, TC_SEC_005)
    report.save("security_report.html")
"""

import html as _html
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Optional

from opensdv.diaglib import (
    DiagSession, DiagTestCase, DiagStep, DiagResult, _NRC,
    _TESTER_ADDR, _ECU_ADDR, _PT_DIAG, _PT_DIAG_ACK,
    _DOIP_VER, _DOIP_INV,
)


# ── ISO/SAE 21434 TARA threat categories relevant to UDS/DoIP diagnostics ─────

TARA_CATEGORIES = {
    "AUTH_BYPASS":     "Authentication Bypass (TARA-THREAT-01) — Attacker gains access "
                       "to privileged UDS services without valid SecurityAccess handshake.",
    "SESSION_ESCAPE":  "Session Boundary Violation (TARA-THREAT-02) — Attacker executes "
                       "operations outside the session context required by the ECU.",
    "DOS_TIMING":      "Denial-of-Service via Timing Abuse (TARA-THREAT-03) — Rapid "
                       "SecurityAccess attempts exhaust delay timer and lock the ECU.",
    "FUZZING_REACHABILITY": "Service Reachability Fuzzing (TARA-THREAT-04) — Sending "
                       "out-of-spec SIDs/DIDs to discover hidden or unprotected services.",
    "MEMORY_PROBE":    "Unauthorized Memory Access (TARA-THREAT-05) — Requesting memory "
                       "regions via WriteMemoryByAddress / RequestDownload without auth.",
}

# Map NRC codes to security interpretation
_NRC_SECURITY_SIGNAL = {
    0x33: ("SECURE", "securityAccessDenied — ECU correctly requires authentication"),
    0x22: ("SECURE", "conditionsNotCorrect — session boundary enforced"),
    0x24: ("SECURE", "requestSequenceError — state machine enforced"),
    0x11: ("INFO",   "serviceNotSupported — service disabled (reduces attack surface)"),
    0x12: ("INFO",   "subFunctionNotSupported — sub-function disabled"),
    0x31: ("INFO",   "requestOutOfRange — OOB input rejected"),
}


@dataclass
class SecurityFinding:
    """A single security observation with TARA mapping."""
    tc_id:         str
    threat:        str           # TARA_CATEGORIES key
    verdict:       str           # SECURE | VULNERABLE | INFO
    nrc:           int           # NRC received (0 = no NRC)
    detail:        str
    duration_ms:   float = 0.0


class SecurityTestCase(DiagTestCase):
    """Extended base class for security tests.  Adds timing helpers and TARA tagging."""

    tara_threat: str = ""        # TARA_CATEGORIES key
    cve_ref:     str = ""        # optional CWE / CVE reference

    def assert_access_denied(self, s: DiagSession, req_hex: str, label: str) -> bool:
        """Assert ECU returns NRC 0x33 (securityAccessDenied) for the request."""
        return self.assert_nrc(s, req_hex, 0x33, label)

    def assert_conditions_not_correct(self, s: DiagSession, req_hex: str, label: str):
        """Assert ECU returns NRC 0x22 (conditionsNotCorrect)."""
        return self.assert_nrc(s, req_hex, 0x22, label)

    def measure_response_time(self, s: DiagSession, req_hex: str,
                               label: str) -> float:
        """Send request and return elapsed milliseconds (records as step)."""
        req_hex = req_hex.replace(" ", "")
        t0 = time.monotonic()
        resp = s.uds_raw(req_hex)
        elapsed = (time.monotonic() - t0) * 1000
        self._record(label, req_hex, resp, "PASS",
                     f"response in {elapsed:.1f} ms", t0)
        return elapsed

    def fuzz_sids(self, s: DiagSession, sids: list[int], label_prefix: str) -> dict:
        """Send a list of SIDs with zero payload; record each result. Returns sid→resp."""
        results = {}
        for sid in sids:
            req_hex = f"{sid:02X}"
            t0 = time.monotonic()
            try:
                resp = s.uds_raw(req_hex)
                nrc = resp[2] if len(resp) >= 3 and resp[0] == 0x7F else None
                label = f"{label_prefix} SID=0x{sid:02X}"
                sig = _NRC_SECURITY_SIGNAL.get(nrc or 0, ("INFO", f"response: {resp.hex()}"))
                self._record(label, req_hex, resp, "PASS", sig[1], t0)
                results[sid] = resp
            except Exception as exc:
                self._record(f"{label_prefix} SID=0x{sid:02X}", req_hex, b"",
                             "ERROR", str(exc), t0)
        return results


# ── Security report (wraps DiagReport with TARA overlay) ─────────────────────

class SecurityReport:
    """Run SecurityTestCase subclasses and generate an ISO/SAE 21434-mapped HTML report."""

    def __init__(self, title: str, ecu_info: dict = None):
        self.title    = title
        self.ecu_info = ecu_info or {}
        self.results: list[DiagResult] = []
        self._host = "localhost"
        self._port = 13400

    def set_target(self, host: str, port: int) -> None:
        self._host = host
        self._port = port

    def run(self, *tc_classes) -> None:
        for cls in tc_classes:
            tc = cls()
            result = tc._run(self._host, self._port)
            result._tc_class = cls
            self.results.append(result)

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.to_html())
        print(f"Security report saved → {path}")

    # ── HTML ──────────────────────────────────────────────────────────────────

    def to_html(self) -> str:
        secure  = sum(1 for r in self.results if r.verdict == "PASS")
        vuln    = sum(1 for r in self.results if r.verdict == "FAIL")
        total   = len(self.results)
        ts      = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())

        rows = ""
        for r in self.results:
            tc_cls = getattr(r, "_tc_class", None)
            threat_key = getattr(tc_cls, "tara_threat", "") if tc_cls else ""
            cve_ref    = getattr(tc_cls, "cve_ref", "") if tc_cls else ""
            threat_desc = TARA_CATEGORIES.get(threat_key, threat_key or "—")
            verdict_cls = {
                "PASS": "verdict-secure", "FAIL": "verdict-vuln",
                "ERROR": "verdict-error",
            }.get(r.verdict, "verdict-info")
            verdict_lbl = {"PASS": "SECURE", "FAIL": "VULNERABLE", "ERROR": "ERROR"}.get(
                r.verdict, r.verdict)

            steps_html = ""
            for st in r.steps:
                sv = {"PASS": "s-pass", "FAIL": "s-fail", "ERROR": "s-err"}.get(st.verdict, "s-info")
                req = _html.escape(st.request_hex or "—")
                resp = _html.escape(st.response_hex or "—")
                steps_html += f"""
                <tr class="{sv}">
                  <td>{_html.escape(st.name)}</td>
                  <td><code>{req}</code></td>
                  <td><code>{resp}</code></td>
                  <td>{_html.escape(st.message)}</td>
                  <td>{st.duration_ms:.0f} ms</td>
                </tr>"""

            rows += f"""
            <details class="tc-card {verdict_cls}" {'open' if r.verdict != 'PASS' else ''}>
              <summary>
                <span class="badge {verdict_cls}">{verdict_lbl}</span>
                <strong>{_html.escape(r.tc_id)}</strong> — {_html.escape(r.tc_name)}
                <span class="dur">{r.duration_ms:.0f} ms</span>
              </summary>
              <div class="tc-body">
                <p class="tc-desc">{_html.escape(r.description)}</p>
                <div class="tara-box">
                  <span class="tara-label">TARA Threat</span>
                  <span class="tara-desc">{_html.escape(threat_desc)}</span>
                  {'<span class="cve-ref">' + _html.escape(cve_ref) + '</span>' if cve_ref else ''}
                </div>
                <table class="steps-table">
                  <thead><tr><th>Step</th><th>Request</th><th>Response</th><th>Result</th><th>Time</th></tr></thead>
                  <tbody>{steps_html}</tbody>
                </table>
                {'<p class="tc-error">Error: ' + _html.escape(r.error) + '</p>' if r.error else ''}
              </div>
            </details>"""

        threat_rows = ""
        for key, desc in TARA_CATEGORIES.items():
            covered = any(
                getattr(getattr(r, "_tc_class", None), "tara_threat", "") == key
                for r in self.results
            )
            threat_rows += f"""<tr>
              <td><code>{key}</code></td>
              <td>{_html.escape(desc[:80])}…</td>
              <td class="{'cov-yes' if covered else 'cov-no'}">{'✓ Covered' if covered else '— Not covered'}</td>
            </tr>"""

        ecu_meta = "".join(
            f"<tr><td>{_html.escape(k)}</td><td>{_html.escape(str(v))}</td></tr>"
            for k, v in self.ecu_info.items()
        )

        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>openSDV — Security Scan Report</title>
<style>
:root {{
  --bg: #0d0f12; --surface: #151920; --border: #1e2530;
  --fg: #e8edf4; --muted: #7a8898; --green: #34d399; --red: #f87171;
  --amber: #f59e0b; --blue: #60a5fa; --purple: #a78bfa;
  --font: 'Segoe UI', system-ui, sans-serif;
  --mono: 'JetBrains Mono', 'Courier New', monospace;
  color-scheme: dark;
}}
*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ background: var(--bg); color: var(--fg); font-family: var(--font);
       font-size: 14px; line-height: 1.6; padding: 24px 20px; }}
.hdr {{ max-width: 900px; margin: 0 auto 32px; }}
.hdr h1 {{ font-size: 22px; font-weight: 700; margin-bottom: 4px; }}
.hdr .sub {{ color: var(--muted); font-size: 12px; font-family: var(--mono); }}
.scoreboard {{ display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 28px; }}
.score-card {{ background: var(--surface); border: 1px solid var(--border);
              border-radius: 8px; padding: 14px 20px; min-width: 120px; }}
.score-card.green {{ border-color: color-mix(in srgb, var(--green) 40%, transparent); }}
.score-card.red   {{ border-color: color-mix(in srgb, var(--red)   40%, transparent); }}
.score-num {{ font-size: 28px; font-weight: 700; color: var(--amber); }}
.score-card.green .score-num {{ color: var(--green); }}
.score-card.red   .score-num {{ color: var(--red);   }}
.score-lbl {{ font-size: 11px; color: var(--muted); font-family: var(--mono); }}
.section-label {{ font-size: 11px; font-family: var(--mono); letter-spacing: .08em;
                  text-transform: uppercase; color: var(--muted); border-bottom: 1px solid var(--border);
                  padding-bottom: 8px; margin: 32px 0 16px; }}
.tc-card {{ background: var(--surface); border: 1px solid var(--border);
            border-radius: 8px; margin-bottom: 10px; overflow: hidden; }}
.tc-card summary {{ display: flex; align-items: center; gap: 10px; padding: 14px 18px;
                    cursor: pointer; list-style: none; }}
.tc-card summary::-webkit-details-marker {{ display: none; }}
.badge {{ font-size: 10px; font-family: var(--mono); font-weight: 700; border-radius: 4px;
          padding: 2px 8px; white-space: nowrap; }}
.verdict-secure .badge {{ background: color-mix(in srgb, var(--green) 15%, transparent); color: var(--green); }}
.verdict-vuln   .badge {{ background: color-mix(in srgb, var(--red)   15%, transparent); color: var(--red);   }}
.verdict-error  .badge {{ background: color-mix(in srgb, var(--amber) 15%, transparent); color: var(--amber); }}
.dur {{ margin-left: auto; font-family: var(--mono); font-size: 11px; color: var(--muted); }}
.tc-body {{ padding: 0 18px 16px; }}
.tc-desc {{ color: var(--muted); font-size: 13px; margin-bottom: 12px; }}
.tara-box {{ background: color-mix(in srgb, var(--purple) 8%, transparent);
             border: 1px solid color-mix(in srgb, var(--purple) 25%, transparent);
             border-radius: 6px; padding: 10px 14px; margin-bottom: 12px; font-size: 12px; }}
.tara-label {{ font-family: var(--mono); color: var(--purple); font-weight: 600;
               margin-right: 8px; font-size: 11px; }}
.cve-ref {{ font-family: var(--mono); color: var(--blue); font-size: 11px; margin-left: 8px; }}
.steps-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
.steps-table th, .steps-table td {{ padding: 6px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
.steps-table th {{ color: var(--muted); font-weight: 600; }}
.s-pass td {{ color: var(--fg); }}
.s-fail td {{ color: var(--red); }}
.s-err  td {{ color: var(--amber); }}
.s-info td {{ color: var(--muted); }}
code {{ font-family: var(--mono); font-size: 11px; }}
table.meta-table {{ border-collapse: collapse; font-size: 12px; }}
table.meta-table td {{ padding: 4px 12px 4px 0; color: var(--muted); }}
table.meta-table td:first-child {{ color: var(--fg); min-width: 120px; }}
.cov-yes {{ color: var(--green); font-size: 12px; }}
.cov-no  {{ color: var(--muted); font-size: 12px; }}
table.tara-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
table.tara-table th, table.tara-table td {{ padding: 8px 12px; border-bottom: 1px solid var(--border); }}
table.tara-table th {{ color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: .06em; }}
</style>
</head>
<body>
<div class="hdr">
  <h1>openSDV — Security Scan Report</h1>
  <div class="sub">ISO/SAE 21434 TARA-mapped UDS/DoIP security test results · {ts}</div>
</div>
<div style="max-width:900px;margin:0 auto">

<div class="scoreboard">
  <div class="score-card green">
    <div class="score-num">{secure}</div>
    <div class="score-lbl">SECURE</div>
  </div>
  <div class="score-card red">
    <div class="score-num">{vuln}</div>
    <div class="score-lbl">VULNERABLE</div>
  </div>
  <div class="score-card">
    <div class="score-num">{total}</div>
    <div class="score-lbl">TOTAL TESTS</div>
  </div>
</div>

{'<table class="meta-table"><tbody>' + ecu_meta + '</tbody></table>' if ecu_meta else ''}

<div class="section-label">Test results — TARA-mapped</div>
{rows}

<div class="section-label">ISO/SAE 21434 TARA threat coverage</div>
<table class="tara-table">
  <thead><tr><th>Threat ID</th><th>Description</th><th>Coverage</th></tr></thead>
  <tbody>{threat_rows}</tbody>
</table>

<div style="margin-top:40px;font-size:11px;font-family:var(--mono);color:var(--muted)">
  Generated by openSDV SecurityScanner — github.com/opensdv/opensdv
</div>
</div>
</body>
</html>"""
