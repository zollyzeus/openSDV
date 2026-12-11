"""openSDV DiagLib — formal UDS diagnostic test framework for QNX SDP 8.0 ECUs.

[SW-OS-002: test cases with named steps, assertions, timing and HTML report generation]
[SW-OS-006: DoIP (ISO 13400-2) connection with routing activation and UDS 0x22 reads of DIDs 0x0101/0x0102]

Provides structured test-case authoring, assertion helpers, step recording, and
HTML report generation.  Designed to look credible as hackathon evidence:

    from opensdv.diaglib import DiagTestCase, DiagSession, DiagReport

    class TC_CC_001(DiagTestCase):
        id          = "TC_CC_001"
        name        = "Diagnostic Session Control"
        description = "..."

        def steps(self, s: DiagSession) -> None:
            resp = s.uds_raw("1001")
            self.assert_positive(resp, 0x10, "default session accepted")
            ...

    report = DiagReport("QNX ECU — CruiseControl", ecu_meta)
    report.run(TC_CC_001, TC_CC_002, ...)
    report.save("diaglib_report.html")
"""
import html as _html
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Optional


# ── DoIP framing (self-contained so diaglib has no dependency on mcp_qnx) ───

_DOIP_VER     = 0x02
_DOIP_INV     = 0xFD
_TESTER_ADDR  = 0x0E80
_ECU_ADDR     = 0x0001
_PT_ROUT_REQ  = 0x0005
_PT_ROUT_RESP = 0x0006
_PT_DIAG      = 0x8001
_PT_DIAG_ACK  = 0x8002

_NRC = {
    0x10: "generalReject",
    0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported",
    0x13: "incorrectMessageLengthOrInvalidFormat",
    0x22: "conditionsNotCorrect",
    0x24: "requestSequenceError",
    0x31: "requestOutOfRange",
    0x33: "securityAccessDenied",
    0x35: "invalidKey",
    0x70: "uploadDownloadNotAccepted",
    0x78: "requestCorrectlyReceivedResponsePending",
}


# Mirrors UDS traffic onto the real vcan0 interface as a CAN FD frame (0x7E0/
#0x7E8, matching opensdv.protocols.uds's own convention), so the running
# openSDV web server's trace monitor picks it up like any other bus traffic
# and the CANoe-alternative UI's trace window shows it live. This process is
# normally separate from the Flask server, so writing to the in-process
# trace buffer directly would not be visible there. Best effort: must not
# fail diaglib when vcan0 isn't present (e.g. running a test case standalone).
_trace_sock = None

def _trace_push(can_id: int, data: bytes) -> None:
    global _trace_sock
    try:
        import opensdv.core.can_io as can_io
        if _trace_sock is None:
            _trace_sock = can_io.open_socket("vcan0", fd=True)
        _trace_sock.send(can_io.encode_fd(can_id, data[:64]))
    except Exception:
        pass


class DiagSession:
    """Managed DoIP TCP connection for one test case. Created by DiagTestCase.run_all()."""

    def __init__(self, host: str, port: int, timeout: float = 5.0):
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        payload = struct.pack(">HB", _TESTER_ADDR, 0x00) + b"\x00" * 4
        self._send(_PT_ROUT_REQ, payload)
        ptype, body = self._recv()
        if ptype != _PT_ROUT_RESP or (len(body) > 4 and body[4] != 0x10):
            raise ConnectionError(f"DoIP routing activation failed (ptype=0x{ptype:04X})")

    def _send(self, ptype: int, payload: bytes = b"") -> None:
        frame = struct.pack(">BBHI", _DOIP_VER, _DOIP_INV, ptype, len(payload)) + payload
        self._sock.sendall(frame)

    def _recv(self):
        hdr = self._recv_exact(8)
        ptype = struct.unpack(">H", hdr[2:4])[0]
        length = struct.unpack(">I", hdr[4:8])[0]
        body = self._recv_exact(length) if length else b""
        return ptype, body

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("DoIP connection closed")
            buf += chunk
        return buf

    def uds_raw(self, hex_str: str) -> bytes:
        """Send UDS request (hex string, spaces OK) and return UDS response bytes."""
        req = bytes.fromhex(hex_str.replace(" ", ""))
        hdr = struct.pack(">HH", _TESTER_ADDR, _ECU_ADDR)
        self._send(_PT_DIAG, hdr + req)
        _trace_push(0x7E0, req)
        while True:
            ptype, body = self._recv()
            if ptype == _PT_DIAG_ACK:
                continue
            resp = body[4:]  # strip src(2) + dst(2)
            _trace_push(0x7E8, resp)
            return resp

    def security_unlock(self, level: int = 1) -> bool:
        """Perform the UDS 0x27 SecurityAccess seed/key handshake (level 1).
        Requires extended session (send '10 03' first). Returns True on
        successful unlock (0x67 0x02 positive response to sendKey)."""
        seed_resp = self.uds_raw(f"27{2*level-1:02X}")
        if len(seed_resp) < 6 or seed_resp[0] != 0x67:
            return False
        seed = struct.unpack(">I", seed_resp[2:6])[0]
        key = seed ^ 0xA5A5A5A5
        key_resp = self.uds_raw(f"27{2*level:02X}" + f"{key:08X}")
        return len(key_resp) >= 2 and key_resp[0] == 0x67

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass

    def __enter__(self): return self
    def __exit__(self, *_): self.close()


# ── Test framework ────────────────────────────────────────────────────────────

@dataclass
class DiagStep:
    name:        str
    request_hex: str           # UDS bytes sent (hex)
    response_hex: str          # UDS bytes received (hex)
    verdict:     str           # PASS | FAIL | SKIP | ERROR
    message:     str           # human-readable assertion result
    duration_ms: float = 0.0


@dataclass
class DiagResult:
    tc_id:       str
    tc_name:     str
    description: str
    verdict:     str           # PASS | FAIL | ERROR | INCONCLUSIVE
    steps:       list = field(default_factory=list)
    duration_ms: float = 0.0
    error:       str = ""      # top-level exception if any


class DiagAssertionError(AssertionError):
    pass


class DiagInconclusive(Exception):
    """Raise inside run_steps() to signal inconclusive (precondition missing, env issue, etc.)."""


class DiagTestCase:
    """Base class.  Subclasses set class attributes and implement run_steps()."""

    id:          str = "TC_UNKNOWN"
    name:        str = "Unnamed test case"
    description: str = ""

    # ---- subclass API -------------------------------------------------------

    def run_steps(self, s: DiagSession) -> None:
        """Override this.  Call self.step_* helpers to record each step."""
        raise NotImplementedError

    # ---- step helpers -------------------------------------------------------

    def _record(self, step_name: str, req_hex: str, resp: bytes,
                verdict: str, message: str, t0: float) -> DiagStep:
        step = DiagStep(
            name=step_name,
            request_hex=req_hex.upper().replace(" ", ""),
            response_hex=resp.hex().upper() if resp else "",
            verdict=verdict,
            message=message,
            duration_ms=round((time.monotonic() - t0) * 1000, 1),
        )
        self._steps.append(step)
        if verdict == "FAIL":
            self._failed = True
        return step

    def assert_positive(self, s: DiagSession, req_hex: str,
                        label: str, *, expected_sid: Optional[int] = None) -> bytes:
        """Send request; assert positive response (SID | 0x40).  Returns response."""
        req_hex = req_hex.replace(" ", "")
        sid = int(req_hex[:2], 16)
        exp_sid = (expected_sid or sid) | 0x40
        t0 = time.monotonic()
        resp = s.uds_raw(req_hex)
        ok = bool(resp) and resp[0] == exp_sid
        self._record(label, req_hex, resp,
                     "PASS" if ok else "FAIL",
                     f"positive 0x{resp[0]:02X}" if ok
                     else f"expected 0x{exp_sid:02X}, got {resp.hex() or '(empty)'}",
                     t0)
        return resp

    def assert_nrc(self, s: DiagSession, req_hex: str,
                   expected_nrc: int, label: str) -> bytes:
        """Send request; assert negative response with specific NRC."""
        req_hex = req_hex.replace(" ", "")
        t0 = time.monotonic()
        resp = s.uds_raw(req_hex)
        ok = (len(resp) >= 3 and resp[0] == 0x7F and resp[2] == expected_nrc)
        nrc_name = _NRC.get(expected_nrc, f"0x{expected_nrc:02X}")
        self._record(label, req_hex, resp,
                     "PASS" if ok else "FAIL",
                     f"NRC {nrc_name} ✓" if ok
                     else f"expected NRC 0x{expected_nrc:02X} ({nrc_name}), got {resp.hex() or '(empty)'}",
                     t0)
        return resp

    def assert_did_uint16(self, s: DiagSession, did: int,
                          expected_range: tuple, label: str) -> int:
        """Read a DID, assert the first uint16 data word is within [lo, hi]."""
        req_hex = f"22{did:04X}"
        t0 = time.monotonic()
        resp = s.uds_raw(req_hex)
        lo, hi = expected_range
        ok = (len(resp) >= 5 and resp[0] == 0x62 and
              struct.unpack(">H", resp[1:3])[0] == did)
        if ok:
            value = struct.unpack(">H", resp[3:5])[0]
            in_range = lo <= value <= hi
            self._record(label, req_hex, resp,
                         "PASS" if in_range else "FAIL",
                         f"DID 0x{did:04X} = {value} (range [{lo},{hi}]) {'✓' if in_range else '✗'}",
                         t0)
            return value
        self._record(label, req_hex, resp, "FAIL",
                     f"bad response: {resp.hex() or '(empty)'}", t0)
        return 0

    def step_info(self, label: str, message: str) -> None:
        """Record an informational step (no network call, always PASS)."""
        self._steps.append(DiagStep(label, "", "", "PASS", message, 0.0))

    # ---- internal -------------------------------------------------------

    def _run(self, host: str, port: int) -> DiagResult:
        self._steps: list[DiagStep] = []
        self._failed = False
        t0 = time.monotonic()
        error = ""
        try:
            with DiagSession(host, port) as s:
                self.run_steps(s)
            verdict = "FAIL" if self._failed else "PASS"
        except DiagInconclusive as exc:
            verdict = "INCONCLUSIVE"
            error = str(exc)
        except Exception as exc:
            verdict = "ERROR"
            error = str(exc)
        duration = round((time.monotonic() - t0) * 1000, 1)
        return DiagResult(
            tc_id=self.id,
            tc_name=self.name,
            description=self.description,
            verdict=verdict,
            steps=list(self._steps),
            duration_ms=duration,
            error=error,
        )


# ── Report runner ─────────────────────────────────────────────────────────────

class DiagReport:
    """Collects results from multiple DiagTestCase subclasses and renders an HTML report."""

    def __init__(self, title: str, ecu_info: dict = None):
        self.title    = title
        self.ecu_info = ecu_info or {}
        self.results:  list[DiagResult] = []
        self._host = "localhost"
        self._port = 13400

    def set_target(self, host: str, port: int) -> None:
        self._host = host
        self._port = port

    def run(self, *tc_classes) -> None:
        """Instantiate and run each test-case class; collect DiagResult."""
        for cls in tc_classes:
            tc = cls()
            result = tc._run(self._host, self._port)
            self.results.append(result)

    # ── HTML generation ───────────────────────────────────────────────────

    def to_html(self) -> str:
        passed       = sum(1 for r in self.results if r.verdict == "PASS")
        failed       = sum(1 for r in self.results if r.verdict == "FAIL")
        errored      = sum(1 for r in self.results if r.verdict == "ERROR")
        inconclusive = sum(1 for r in self.results if r.verdict == "INCONCLUSIVE")
        total        = len(self.results)
        pct      = int(100 * passed / total) if total else 0
        ts       = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())

        ecu_rows = "".join(
            f"<tr><td>{_e(k)}</td><td><code>{_e(str(v))}</code></td></tr>"
            for k, v in self.ecu_info.items()
        )

        tc_cards = "".join(self._render_tc(r) for r in self.results)

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(self.title)}</title>
<style>
:root {{
  --bg: #0f1117; --bg2: #1a1d27; --bg3: #22263a;
  --fg: #e8eaf0; --fg2: #9ea5b8; --fg3: #6b7290;
  --pass: #22c55e; --pass-bg: #052e16;
  --fail: #ef4444; --fail-bg: #2d0a0a;
  --err:  #f59e0b; --err-bg:  #2d1700;
  --skip: #64748b; --skip-bg: #1e2535;
  --inc:  #f59e0b; --inc-bg:  #2d1f00;
  --accent: #6366f1;
  --border: #2d3252;
  --radius: 8px;
  --mono: "JetBrains Mono", "Fira Code", "Cascadia Code", monospace;
  --sans: "Inter", system-ui, -apple-system, sans-serif;
  color-scheme: dark;
}}
*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0 }}
body {{ background: var(--bg); color: var(--fg); font-family: var(--sans); font-size: 14px; line-height: 1.6 }}
a {{ color: var(--accent); text-decoration: none }}

/* ── header ── */
.hdr {{ background: var(--bg2); border-bottom: 1px solid var(--border); padding: 20px 32px }}
.hdr-top {{ display: flex; align-items: center; gap: 16px; flex-wrap: wrap }}
.logo {{ font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase;
         color: var(--accent); background: var(--bg3); padding: 4px 10px; border-radius: 4px }}
.hdr h1 {{ font-size: 22px; font-weight: 600 }}
.hdr-meta {{ margin-top: 6px; font-size: 12px; color: var(--fg3) }}

/* ── summary bar ── */
.summary {{ display: flex; gap: 16px; flex-wrap: wrap; padding: 20px 32px }}
.stat {{ flex: 1; min-width: 120px; background: var(--bg2); border: 1px solid var(--border);
         border-radius: var(--radius); padding: 14px 18px; text-align: center }}
.stat .num {{ font-size: 36px; font-weight: 700; line-height: 1 }}
.stat .lbl {{ font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: var(--fg2); margin-top: 4px }}
.pass-num {{ color: var(--pass) }}
.fail-num {{ color: var(--fail) }}
.err-num  {{ color: var(--err)  }}
.prog-wrap {{ padding: 0 32px 24px; display: flex; align-items: center; gap: 12px }}
.prog {{ flex: 1; height: 10px; background: var(--bg3); border-radius: 5px; overflow: hidden }}
.prog-fill {{ height: 100%; background: var(--pass); border-radius: 5px; transition: width .4s }}
.prog-pct {{ font-size: 13px; font-weight: 600; color: var(--pass); min-width: 36px; text-align: right }}

/* ── ECU info ── */
.section {{ padding: 0 32px 24px }}
.section h2 {{ font-size: 13px; font-weight: 600; text-transform: uppercase; letter-spacing: .08em;
               color: var(--fg2); margin-bottom: 10px }}
.info-table {{ border-collapse: collapse; font-size: 13px }}
.info-table td {{ padding: 5px 14px 5px 0; border-bottom: 1px solid var(--border); vertical-align: top }}
.info-table td:first-child {{ color: var(--fg2); white-space: nowrap; padding-right: 24px }}

/* ── test-case cards ── */
.tc-grid {{ padding: 0 32px 32px; display: flex; flex-direction: column; gap: 16px }}
.tc {{ background: var(--bg2); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden }}
.tc-head {{ display: flex; align-items: center; gap: 12px; padding: 14px 18px; cursor: pointer;
            user-select: none }}
.tc-head:hover {{ background: var(--bg3) }}
.badge {{ font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 4px; white-space: nowrap }}
.badge-PASS         {{ background: var(--pass-bg); color: var(--pass) }}
.badge-FAIL         {{ background: var(--fail-bg); color: var(--fail) }}
.badge-ERROR        {{ background: var(--err-bg);  color: var(--err)  }}
.badge-INCONCLUSIVE {{ background: var(--inc-bg);  color: var(--inc)  }}
.tc-id {{ font-size: 12px; font-weight: 700; font-family: var(--mono); color: var(--fg2) }}
.tc-name {{ flex: 1; font-weight: 600; font-size: 14px }}
.tc-dur {{ font-size: 12px; color: var(--fg3) }}
.tc-chevron {{ font-size: 12px; color: var(--fg3); transition: transform .2s }}
.tc-body {{ display: none; padding: 0 18px 14px }}
.tc.open .tc-chevron {{ transform: rotate(90deg) }}
.tc.open .tc-body {{ display: block }}
.tc-desc {{ font-size: 13px; color: var(--fg2); margin-bottom: 12px }}
.tc-error {{ background: var(--err-bg); color: var(--err); font-family: var(--mono); font-size: 12px;
             padding: 10px 12px; border-radius: 6px; margin-bottom: 10px }}

/* ── steps table ── */
.steps {{ width: 100%; border-collapse: collapse; font-size: 13px }}
.steps th {{ text-align: left; padding: 6px 10px; font-size: 11px; font-weight: 600; letter-spacing: .06em;
              text-transform: uppercase; color: var(--fg3); background: var(--bg3);
              border-bottom: 1px solid var(--border) }}
.steps td {{ padding: 7px 10px; border-bottom: 1px solid var(--border); vertical-align: top }}
.steps tr:last-child td {{ border-bottom: none }}
.steps tr:hover td {{ background: var(--bg3) }}
.verdict {{ font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 3px; white-space: nowrap }}
.verdict-PASS {{ background: var(--pass-bg); color: var(--pass) }}
.verdict-FAIL {{ background: var(--fail-bg); color: var(--fail) }}
.verdict-ERROR {{ background: var(--err-bg);  color: var(--err)  }}
.verdict-SKIP {{ background: var(--skip-bg);  color: var(--skip) }}
.hex {{ font-family: var(--mono); font-size: 11px; color: var(--fg2) }}
.hex-req {{ color: #7dd3fc }}
.hex-resp {{ color: #86efac }}
.msg {{ color: var(--fg) }}

/* ── footer ── */
footer {{ text-align: center; padding: 24px; font-size: 12px; color: var(--fg3);
          border-top: 1px solid var(--border) }}

@media (max-width: 600px) {{
  .summary {{ padding: 12px 16px; gap: 10px }}
  .section, .tc-grid, .prog-wrap {{ padding-left: 16px; padding-right: 16px }}
  .hdr {{ padding: 14px 16px }}
  .tc-head {{ padding: 12px 14px; flex-wrap: wrap }}
}}
</style>
</head>
<body>

<header class="hdr">
  <div class="hdr-top">
    <span class="logo">openSDV DiagLib</span>
    <h1>{_e(self.title)}</h1>
  </div>
  <div class="hdr-meta">Generated {ts}</div>
</header>

<div class="summary">
  <div class="stat"><div class="num">{total}</div><div class="lbl">Total</div></div>
  <div class="stat"><div class="num pass-num">{passed}</div><div class="lbl">Passed</div></div>
  <div class="stat"><div class="num fail-num">{failed}</div><div class="lbl">Failed</div></div>
  <div class="stat"><div class="num err-num">{errored}</div><div class="lbl">Error</div></div>
  <div class="stat"><div class="num" style="color:var(--inc)">{inconclusive}</div><div class="lbl">Inconclusive</div></div>
</div>
<div class="prog-wrap">
  <div class="prog"><div class="prog-fill" style="width:{pct}%"></div></div>
  <span class="prog-pct">{pct}%</span>
</div>

{('<div class="section"><h2>ECU Under Test</h2><table class="info-table">' + ecu_rows + '</table></div>') if ecu_rows else ''}

<div class="section">
  <h2>Test Cases ({total})</h2>
</div>
<div class="tc-grid">
{tc_cards}
</div>

<footer>openSDV &mdash; QNX Global Hackathon 2026 &mdash; DiagLib diagnostic test report</footer>

<script>
document.querySelectorAll('.tc-head').forEach(h => {{
  h.addEventListener('click', () => h.closest('.tc').classList.toggle('open'));
}});
// Auto-open failing and inconclusive cases
document.querySelectorAll('.tc').forEach(tc => {{
  if (tc.querySelector('.badge-FAIL, .badge-ERROR, .badge-INCONCLUSIVE')) tc.classList.add('open');
}});
</script>
</body>
</html>"""

    def _render_tc(self, r: DiagResult) -> str:
        step_rows = "".join(self._render_step(i, s) for i, s in enumerate(r.steps))
        err_block = (f'<div class="tc-error">⚠ {_e(r.error)}</div>' if r.error else "")
        steps_table = f"""
<table class="steps">
  <thead><tr>
    <th>#</th><th>Step</th><th>Request</th><th>Response</th><th>Verdict</th><th>ms</th><th>Message</th>
  </tr></thead>
  <tbody>{step_rows}</tbody>
</table>""" if r.steps else "<p style='color:var(--fg3);font-size:13px'>No steps recorded.</p>"
        return f"""
<div class="tc">
  <div class="tc-head">
    <span class="badge badge-{r.verdict}">{r.verdict}</span>
    <span class="tc-id">{_e(r.tc_id)}</span>
    <span class="tc-name">{_e(r.tc_name)}</span>
    <span class="tc-dur">{r.duration_ms:.0f} ms</span>
    <span class="tc-chevron">▶</span>
  </div>
  <div class="tc-body">
    {'<p class="tc-desc">' + _e(r.description) + '</p>' if r.description else ''}
    {err_block}
    {steps_table}
  </div>
</div>"""

    @staticmethod
    def _render_step(i: int, s: DiagStep) -> str:
        req  = f'<code class="hex hex-req">{_e(s.request_hex)}</code>'  if s.request_hex  else ""
        resp = f'<code class="hex hex-resp">{_e(s.response_hex)}</code>' if s.response_hex else ""
        return (f'<tr>'
                f'<td style="color:var(--fg3)">{i+1}</td>'
                f'<td class="msg">{_e(s.name)}</td>'
                f'<td>{req}</td>'
                f'<td>{resp}</td>'
                f'<td><span class="verdict verdict-{s.verdict}">{s.verdict}</span></td>'
                f'<td style="color:var(--fg3);white-space:nowrap">{s.duration_ms:.1f}</td>'
                f'<td class="msg">{_e(s.message)}</td>'
                f'</tr>')

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.to_html())


def _e(s: str) -> str:
    return _html.escape(str(s))
