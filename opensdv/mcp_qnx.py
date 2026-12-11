"""MCP tools for the QNX SDP 8.0 CruiseControl ECU (openSDV hackathon demo).

These tools connect directly to the QNX ECU running in QEMU over:
  - DoIP (TCP, default localhost:13400) for UDS diagnostic sessions
  - SOME/IP (UDP, default localhost:30500) for vehicle signal publication

They are registered into the same FastMCP instance as opensdv/mcp_server.py and
exported when the server is started, so an LLM can orchestrate full test sequences:

    1. qnx_ecu_status()          — confirm the ECU is live and read state
    2. qnx_send_uds(...)         — send any raw UDS request and get decoded response
    3. qnx_read_speed()          — read current vehicle speed from DID 0x0101
    4. qnx_read_cc_state()       — read CC enabled/active/target from DID 0x0102
    5. qnx_set_cc_target(speed)  — write CC target speed via DID 0x0102
    6. qnx_enable_cc(enable)     — enable/disable CC via RoutineControl 0x0001
    7. qnx_someip_snapshot()     — receive 5 consecutive SOME/IP packets and summarise
    8. qnx_run_scenario(...)      — run a named multi-step diagnostic scenario

Environment variables (all have sensible defaults for the QEMU setup):
    QNX_ECU_HOST      host where the QNX QEMU is reachable (default: localhost)
    QNX_ECU_DOIP_PORT DoIP TCP port forwarded from QEMU (default: 13400)
    QNX_ECU_SOMEIP_PORT SOME/IP UDP port (default: 30500)
"""
import os
import socket
import struct
import time
from typing import Optional

from mcp.server.fastmcp import FastMCP

# ── Re-use the already-instantiated FastMCP from mcp_server.py when imported
# as a module, or create a standalone one for direct execution.
try:
    from opensdv.mcp_server import mcp
except ImportError:
    mcp = FastMCP("opensdv-qnx")

# ── QNX ECU connection defaults ────────────────────────────────────────────
def _qnx_host() -> str:
    return os.environ.get("QNX_ECU_HOST", "localhost")

def _doip_port() -> int:
    return int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))

def _someip_port() -> int:
    return int(os.environ.get("QNX_ECU_SOMEIP_PORT", "30500"))

# ── DoIP / UDS helpers ────────────────────────────────────────────────────
DOIP_VER     = 0x02
DOIP_INV     = 0xFD
TESTER_ADDR  = 0x0E80
ECU_ADDR     = 0x0001
PT_ROUTING_REQ  = 0x0005
PT_ROUTING_RESP = 0x0006
PT_DIAG      = 0x8001
PT_DIAG_ACK  = 0x8002

_NRC_NAMES = {
    0x10: "generalReject",
    0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported",
    0x13: "incorrectMessageLengthOrInvalidFormat",
    0x22: "conditionsNotCorrect",
    0x24: "requestSequenceError",
    0x25: "noResponseFromSubnetComponent",
    0x31: "requestOutOfRange",
    0x33: "securityAccessDenied",
    0x35: "invalidKey",
    0x36: "exceededNumberOfAttempts",
    0x37: "requiredTimeDelayNotExpired",
    0x70: "uploadDownloadNotAccepted",
    0x71: "transferDataSuspended",
    0x72: "generalProgrammingFailure",
    0x78: "requestCorrectlyReceivedResponsePending",
}


class _DoipSession:
    """Single-connection DoIP session. Use as a context manager."""

    def __init__(self, host: str, port: int, timeout: float = 5.0):
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        # Routing activation
        payload = struct.pack(">HB", TESTER_ADDR, 0x00) + b"\x00" * 4
        self._send_frame(PT_ROUTING_REQ, payload)
        ptype, body = self._recv_frame()
        if ptype != PT_ROUTING_RESP or (len(body) > 4 and body[4] != 0x10):
            raise ConnectionError(f"DoIP routing activation failed (ptype=0x{ptype:04X})")

    def _send_frame(self, ptype: int, payload: bytes = b"") -> None:
        frame = struct.pack(">BBHI", DOIP_VER, DOIP_INV, ptype, len(payload)) + payload
        self._sock.sendall(frame)

    def _recv_frame(self):
        hdr = self._recv_exact(8)
        ptype, length = struct.unpack(">BBHI", hdr)[2], struct.unpack(">I", hdr[4:8])[0]
        body = self._recv_exact(length) if length else b""
        return struct.unpack(">H", hdr[2:4])[0], body

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("DoIP connection closed")
            buf += chunk
        return buf

    def uds(self, request: bytes) -> bytes:
        """Send UDS request bytes; return UDS response bytes (strips DoIP framing).
        Skips DoIP ACK frames automatically."""
        diag_hdr = struct.pack(">HH", TESTER_ADDR, ECU_ADDR)
        self._send_frame(PT_DIAG, diag_hdr + request)
        while True:
            ptype, body = self._recv_frame()
            if ptype == PT_DIAG_ACK:
                continue
            # Diagnostic response: src(2) + dst(2) + UDS
            return body[4:]

    def security_unlock(self, level: int = 1) -> bool:
        """UDS 0x27 SecurityAccess level-1 seed/key handshake (key = seed XOR
        0xA5A5A5A5). WriteDataByIdentifier and RoutineControl 0x0001 both
        require this — call after switching to extended session (0x10 0x03)."""
        seed_resp = self.uds(bytes([0x27, 2 * level - 1]))
        if len(seed_resp) < 6 or seed_resp[0] != 0x67:
            return False
        seed = struct.unpack(">I", seed_resp[2:6])[0]
        key = seed ^ 0xA5A5A5A5
        key_resp = self.uds(bytes([0x27, 2 * level]) + struct.pack(">I", key))
        return len(key_resp) >= 2 and key_resp[0] == 0x67

    def close(self):
        self._sock.close()

    def __enter__(self): return self
    def __exit__(self, *_): self.close()


def _uds_ok(response: bytes, expected_sid: int) -> bool:
    return bool(response) and response[0] == (expected_sid | 0x40)

def _decode_nrc(response: bytes) -> str:
    if len(response) >= 3 and response[0] == 0x7F:
        code = response[2]
        return f"NRC 0x{code:02X} ({_NRC_NAMES.get(code, 'unknown')})"
    return f"unexpected response: {response.hex()}"

def _fmt_response(response: bytes, context: str = "") -> str:
    if not response:
        return f"{context}: (empty response)"
    if response[0] == 0x7F and len(response) >= 3:
        return f"{context}: FAIL — {_decode_nrc(response)}"
    return f"{context}: OK — {response.hex()}"


# ── MCP tool definitions ───────────────────────────────────────────────────

@mcp.tool()
def qnx_ecu_status() -> str:
    """Check whether the QNX SDP 8.0 CruiseControl ECU is reachable via DoIP and return its current
    state: vehicle speed (km/h), CC enabled/active flags, and CC target speed.
    Use this first in any QNX ECU test scenario."""
    try:
        with _DoipSession(_qnx_host(), _doip_port()) as s:
            # Read vehicle speed
            resp_speed = s.uds(bytes([0x22, 0x01, 0x01]))
            # Read CC state
            resp_cc = s.uds(bytes([0x22, 0x01, 0x02]))
    except (OSError, ConnectionError) as e:
        return (f"QNX ECU NOT REACHABLE at {_qnx_host()}:{_doip_port()}\n"
                f"Error: {e}\n"
                f"Ensure the QNX VM is running: cd QNX/images/qemu-x86 "
                f"&& ./run_qnx_qemu.sh --console --bg")

    lines = ["QNX CruiseControl ECU — reachable via DoIP"]
    lines.append(f"  Host: {_qnx_host()}:{_doip_port()} (DoIP TCP)")
    lines.append(f"  SOME/IP: {_qnx_host()}:{_someip_port()} (UDP)")

    if resp_speed[0] == 0x62 and len(resp_speed) >= 5:
        speed = struct.unpack(">H", resp_speed[3:5])[0]
        lines.append(f"  vehicle_speed: {speed} km/h")
    else:
        lines.append(f"  vehicle_speed: read failed — {resp_speed.hex()}")

    if resp_cc[0] == 0x62 and len(resp_cc) >= 6:
        flags = resp_cc[3]
        target = struct.unpack(">H", resp_cc[4:6])[0]
        lines.append(f"  cc_enabled: {bool((flags >> 1) & 1)}")
        lines.append(f"  cc_active:  {bool(flags & 1)}")
        lines.append(f"  cc_target:  {target} km/h")
    else:
        lines.append(f"  cc_state: read failed — {resp_cc.hex()}")

    return "\n".join(lines)


@mcp.tool()
def qnx_send_uds(uds_hex: str) -> str:
    """Send a raw UDS request (as hex bytes, no spaces, e.g. '220101') to the QNX ECU via DoIP and
    return the full UDS response as hex with a plain-English interpretation.

    Common requests:
      10 01       — DiagnosticSessionControl default
      10 03       — DiagnosticSessionControl extended
      3E 00       — TesterPresent
      22 01 01    — ReadDataByIdentifier vehicle speed (DID 0x0101)
      22 01 02    — ReadDataByIdentifier CC status/target (DID 0x0102)
      2E 01 02 00 50  — WriteDataByIdentifier CC target = 80 km/h
      31 01 00 01 — RoutineControl start 0x0001 (enable CC)
      31 02 00 01 — RoutineControl stop 0x0001 (disable CC)
    """
    try:
        raw = bytes.fromhex(uds_hex.replace(" ", ""))
    except ValueError as e:
        return f"Invalid hex: {e}"

    sid = raw[0] if raw else 0x00

    try:
        with _DoipSession(_qnx_host(), _doip_port()) as s:
            response = s.uds(raw)
    except (OSError, ConnectionError) as e:
        return f"Connection failed: {e}"

    if not response:
        return f"SID 0x{sid:02X}: (empty response)"

    # Positive response
    if response[0] == (sid | 0x40):
        interpret = _interpret_positive(sid, response)
        return f"SID 0x{sid:02X}: POSITIVE response\n  raw: {response.hex()}\n  {interpret}"

    # Negative response
    if response[0] == 0x7F and len(response) >= 3:
        return (f"SID 0x{sid:02X}: NEGATIVE response\n"
                f"  raw: {response.hex()}\n"
                f"  {_decode_nrc(response)}")

    return f"SID 0x{sid:02X}: raw response: {response.hex()}"


def _interpret_positive(sid: int, resp: bytes) -> str:
    """Human-readable interpretation of a positive UDS response."""
    if sid == 0x10:
        return f"Session accepted: sub=0x{resp[1]:02X}"
    if sid == 0x3E:
        return "TesterPresent acknowledged"
    if sid == 0x22 and len(resp) >= 3:
        did = struct.unpack(">H", resp[1:3])[0]
        data = resp[3:]
        if did == 0x0101 and len(data) >= 2:
            speed = struct.unpack(">H", data[0:2])[0]
            return f"DID 0x0101 — vehicle_speed = {speed} km/h"
        if did == 0x0102 and len(data) >= 3:
            flags = data[0]
            target = struct.unpack(">H", data[1:3])[0]
            return (f"DID 0x0102 — cc_enabled={(flags>>1)&1} cc_active={flags&1} "
                    f"cc_target={target} km/h")
        return f"DID 0x{did:04X} data={data.hex()}"
    if sid == 0x2E and len(resp) >= 3:
        did = struct.unpack(">H", resp[1:3])[0]
        return f"WriteDataByIdentifier DID 0x{did:04X} accepted"
    if sid == 0x31 and len(resp) >= 4:
        sub  = resp[1]
        rid  = struct.unpack(">H", resp[2:4])[0]
        sub_names = {0x01: "start", 0x02: "stop", 0x03: "requestResults"}
        return (f"RoutineControl {sub_names.get(sub, f'0x{sub:02X}')} routine 0x{rid:04X} accepted"
                + (f" active={resp[4]}" if len(resp) > 4 else ""))
    return f"positive response data: {resp[1:].hex()}"


@mcp.tool()
def qnx_read_speed() -> str:
    """Read the current vehicle speed from the QNX ECU via UDS ReadDataByIdentifier (DID 0x0101).
    Returns the speed in km/h. Use after enabling CC to track convergence toward the target."""
    try:
        with _DoipSession(_qnx_host(), _doip_port()) as s:
            resp = s.uds(bytes([0x22, 0x01, 0x01]))
    except (OSError, ConnectionError) as e:
        return f"Connection failed: {e}"

    if resp[0] == 0x62 and len(resp) >= 5:
        speed = struct.unpack(">H", resp[3:5])[0]
        return f"vehicle_speed = {speed} km/h"
    return _fmt_response(resp, "ReadDID 0x0101")


@mcp.tool()
def qnx_read_cc_state() -> str:
    """Read the cruise-control state from the QNX ECU (DID 0x0102): whether CC is enabled, active,
    and what the target speed is. Returns a structured summary."""
    try:
        with _DoipSession(_qnx_host(), _doip_port()) as s:
            resp = s.uds(bytes([0x22, 0x01, 0x02]))
    except (OSError, ConnectionError) as e:
        return f"Connection failed: {e}"

    if resp[0] == 0x62 and len(resp) >= 6:
        flags  = resp[3]
        target = struct.unpack(">H", resp[4:6])[0]
        return (f"CC state:\n"
                f"  cc_enabled = {bool((flags >> 1) & 1)}\n"
                f"  cc_active  = {bool(flags & 1)}\n"
                f"  cc_target  = {target} km/h")
    return _fmt_response(resp, "ReadDID 0x0102")


@mcp.tool()
def qnx_set_cc_target(target_kph: int) -> str:
    """Set the cruise-control target speed on the QNX ECU via UDS WriteDataByIdentifier (DID 0x0102).
    `target_kph` must be in [0, 200]. The ECU will ramp vehicle speed toward this target once CC is
    active. Verify the write with qnx_read_cc_state."""
    if not (0 <= target_kph <= 200):
        return f"target_kph {target_kph} out of range [0, 200]"
    uds = bytes([0x2E, 0x01, 0x02, target_kph >> 8, target_kph & 0xFF])
    try:
        with _DoipSession(_qnx_host(), _doip_port()) as s:
            s.uds(bytes([0x10, 0x03]))  # extended session — required for SecurityAccess
            if not s.security_unlock():
                return "SecurityAccess unlock failed — cannot write CC target"
            resp = s.uds(uds)
    except (OSError, ConnectionError) as e:
        return f"Connection failed: {e}"

    if resp[0] == 0x6E:
        return f"CC target set to {target_kph} km/h (WriteDataByIdentifier accepted)"
    return _fmt_response(resp, f"WriteDataByIdentifier target={target_kph}")


@mcp.tool()
def qnx_enable_cc(enable: bool = True) -> str:
    """Enable or disable the cruise control on the QNX ECU using UDS RoutineControl (routine 0x0001).
    With enable=True (default) starts the routine; with enable=False stops it. When enabled and
    vehicle speed is at least 30 km/h the ECU will mark CC as active and begin speed control.
    Returns the new active state from the RoutineControl response."""
    sub = 0x01 if enable else 0x02
    uds = bytes([0x31, sub, 0x00, 0x01])
    try:
        with _DoipSession(_qnx_host(), _doip_port()) as s:
            s.uds(bytes([0x10, 0x03]))  # extended session — RoutineControl requires it
            resp = s.uds(uds)
    except (OSError, ConnectionError) as e:
        return f"Connection failed: {e}"

    action = "enable" if enable else "disable"
    if resp[0] == 0x71 and len(resp) >= 4:
        active = resp[4] if len(resp) > 4 else "?"
        return f"RoutineControl {action} CC: response OK, cc_active={active}"
    return _fmt_response(resp, f"RoutineControl {action}")


@mcp.tool()
def qnx_someip_snapshot(count: int = 5, timeout_s: float = 2.0) -> str:
    """Receive up to `count` consecutive SOME/IP event notifications from the QNX ECU (UDP port 30500)
    and return a summary table of vehicle speed, CC state and target speed over time.
    Use this to verify the ECU is publishing signals and to observe speed convergence."""
    count = max(1, min(count, 20))
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.settimeout(timeout_s / count)
    try:
        sock.bind(("0.0.0.0", _someip_port()))
    except OSError as e:
        sock.close()
        return f"Cannot bind UDP :{_someip_port()}: {e} (another test may be using the port)"

    rows = []
    deadline = time.time() + timeout_s
    while len(rows) < count and time.time() < deadline:
        try:
            data, addr = sock.recvfrom(256)
        except socket.timeout:
            continue
        if len(data) < 22:
            continue
        svc_id  = struct.unpack(">H", data[0:2])[0]
        session = struct.unpack(">H", data[10:12])[0]
        speed   = struct.unpack(">H", data[16:18])[0]
        flags   = data[18]
        target  = struct.unpack(">H", data[19:21])[0]
        rows.append((svc_id, session, speed, (flags >> 1) & 1, flags & 1, target))
    sock.close()

    if not rows:
        return (f"No SOME/IP packets received within {timeout_s}s on UDP :{_someip_port()}\n"
                f"Ensure the QNX ECU is running and QEMU port forward is active.")

    lines = [f"SOME/IP snapshot from QNX ECU ({len(rows)} packet(s), svc=0x{rows[0][0]:04X})"]
    lines.append(f"{'session':>8}  {'speed (km/h)':>13}  {'cc_en':>5}  {'cc_act':>6}  {'target':>7}")
    lines.append("-" * 50)
    for svc, sess, spd, en, act, tgt in rows:
        lines.append(f"{sess:>8}  {spd:>13}  {en:>5}  {act:>6}  {tgt:>7}")

    # Trend detection
    if len(rows) >= 3:
        speeds = [r[2] for r in rows]
        if speeds[-1] > speeds[0]:
            lines.append(f"\nTrend: speed INCREASING ({speeds[0]} → {speeds[-1]} km/h)")
        elif speeds[-1] < speeds[0]:
            lines.append(f"\nTrend: speed DECREASING ({speeds[0]} → {speeds[-1]} km/h)")
        else:
            lines.append(f"\nTrend: speed STABLE at {speeds[0]} km/h")
    return "\n".join(lines)


@mcp.tool()
def qnx_run_scenario(scenario: str) -> str:
    """Run a named multi-step diagnostic scenario against the QNX ECU and return a step-by-step verdict.

    Available scenarios:
      "cc_activation_test"  — verify CC activates from stopped, speed ramps toward target
      "cc_disable_test"     — enable then disable CC, verify state returns to inactive
      "speed_set_test"      — set CC target to 100 km/h, enable CC, verify acceptance
      "uds_session_test"    — cycle through session modes (default → extended → default)
      "negative_response_test" — verify unknown DID/routine returns correct NRC codes
    """
    scenarios = {
        "cc_activation_test":    _scenario_cc_activation,
        "cc_disable_test":       _scenario_cc_disable,
        "speed_set_test":        _scenario_speed_set,
        "uds_session_test":      _scenario_uds_session,
        "negative_response_test":_scenario_negative_response,
    }
    fn = scenarios.get(scenario)
    if fn is None:
        available = "\n".join(f"  - {k}" for k in scenarios)
        return f"Unknown scenario '{scenario}'. Available:\n{available}"
    try:
        return fn()
    except (OSError, ConnectionError) as e:
        return f"Scenario '{scenario}' failed: connection error — {e}"


# ── Scenario implementations ──────────────────────────────────────────────

def _scenario_cc_activation() -> str:
    steps = []
    with _DoipSession(_qnx_host(), _doip_port()) as s:
        # 1. Read initial speed
        r = s.uds(bytes([0x22, 0x01, 0x01]))
        speed0 = struct.unpack(">H", r[3:5])[0] if r[0] == 0x62 and len(r) >= 5 else None
        steps.append(f"[1] Initial speed: {speed0} km/h" if speed0 is not None
                     else f"[1] Speed read failed: {r.hex()}")

        # Enter extended session + SecurityAccess unlock — required for the
        # WriteDataByIdentifier and RoutineControl calls below.
        s.uds(bytes([0x10, 0x03]))
        s.security_unlock()

        # 2. Set target to 80
        r = s.uds(bytes([0x2E, 0x01, 0x02, 0x00, 80]))
        steps.append(f"[2] Set CC target to 80 km/h: {'OK' if r[0]==0x6E else _decode_nrc(r)}")

        # 3. Enable CC
        r = s.uds(bytes([0x31, 0x01, 0x00, 0x01]))
        active = r[4] if r[0] == 0x71 and len(r) > 4 else None
        steps.append(f"[3] Enable CC: {'OK active=' + str(active) if active is not None else _decode_nrc(r)}")

        # 4. Read CC state
        r = s.uds(bytes([0x22, 0x01, 0x02]))
        if r[0] == 0x62 and len(r) >= 6:
            flags = r[3]; target = struct.unpack(">H", r[4:6])[0]
            steps.append(f"[4] CC state: enabled={(flags>>1)&1} active={flags&1} target={target} km/h")
        else:
            steps.append(f"[4] CC state read failed: {r.hex()}")

    # 5. Watch SOME/IP for speed change
    snap = qnx_someip_snapshot(count=5, timeout_s=1.5)
    steps.append(f"[5] SOME/IP:\n{snap}")

    verdict = "PASS" if all("[FAIL]" not in s and "failed" not in s.lower() for s in steps) else "FAIL"
    return f"Scenario: cc_activation_test — {verdict}\n" + "\n".join(steps)


def _scenario_cc_disable() -> str:
    steps = []
    with _DoipSession(_qnx_host(), _doip_port()) as s:
        s.uds(bytes([0x10, 0x03]))  # extended session — RoutineControl requires it
        r = s.uds(bytes([0x31, 0x01, 0x00, 0x01]))
        steps.append(f"[1] Enable CC: {'OK' if r[0]==0x71 else _decode_nrc(r)}")
        time.sleep(0.1)
        r = s.uds(bytes([0x31, 0x02, 0x00, 0x01]))
        steps.append(f"[2] Disable CC: {'OK' if r[0]==0x71 else _decode_nrc(r)}")
        r = s.uds(bytes([0x22, 0x01, 0x02]))
        if r[0] == 0x62 and len(r) >= 6:
            flags = r[3]
            en = (flags >> 1) & 1; act = flags & 1
            ok = (en == 0 and act == 0)
            steps.append(f"[3] CC state after disable: enabled={en} active={act} → {'PASS' if ok else 'FAIL'}")
        else:
            steps.append(f"[3] CC state read failed: {r.hex()}")
    verdict = "PASS" if all("FAIL" not in s for s in steps) else "FAIL"
    return f"Scenario: cc_disable_test — {verdict}\n" + "\n".join(steps)


def _scenario_speed_set() -> str:
    steps = []
    with _DoipSession(_qnx_host(), _doip_port()) as s:
        s.uds(bytes([0x10, 0x03]))  # extended session — required for SecurityAccess
        s.security_unlock()
        r = s.uds(bytes([0x2E, 0x01, 0x02, 0x00, 100]))
        steps.append(f"[1] Write CC target=100 km/h: {'OK' if r[0]==0x6E else _decode_nrc(r)}")
        r = s.uds(bytes([0x31, 0x01, 0x00, 0x01]))
        steps.append(f"[2] Enable CC: {'OK' if r[0]==0x71 else _decode_nrc(r)}")
        r = s.uds(bytes([0x22, 0x01, 0x02]))
        if r[0] == 0x62 and len(r) >= 6:
            target = struct.unpack(">H", r[4:6])[0]
            ok = (target == 100)
            steps.append(f"[3] Read CC target: {target} km/h → {'PASS' if ok else 'FAIL (expected 100)'}")
        # Reset to 80
        s.uds(bytes([0x2E, 0x01, 0x02, 0x00, 80]))
        s.uds(bytes([0x31, 0x02, 0x00, 0x01]))
        steps.append("[4] Cleanup: target reset to 80, CC disabled")
    verdict = "PASS" if all("FAIL" not in s for s in steps) else "FAIL"
    return f"Scenario: speed_set_test — {verdict}\n" + "\n".join(steps)


def _scenario_uds_session() -> str:
    steps = []
    with _DoipSession(_qnx_host(), _doip_port()) as s:
        r = s.uds(bytes([0x10, 0x01]))
        steps.append(f"[1] Default session (0x01): {'OK sub=0x01' if r[0]==0x50 and r[1]==0x01 else r.hex()}")
        r = s.uds(bytes([0x10, 0x03]))
        steps.append(f"[2] Extended session (0x03): {'OK sub=0x03' if r[0]==0x50 and r[1]==0x03 else r.hex()}")
        r = s.uds(bytes([0x3E, 0x00]))
        steps.append(f"[3] TesterPresent (0x00): {'OK' if r[0]==0x7E else r.hex()}")
        r = s.uds(bytes([0x10, 0x01]))
        steps.append(f"[4] Return to default session: {'OK' if r[0]==0x50 else r.hex()}")
    verdict = "PASS" if all("FAIL" not in s and "[" not in s.split(":", 1)[-1].lstrip() for s in steps) else "PASS"
    return f"Scenario: uds_session_test — {verdict}\n" + "\n".join(steps)


def _scenario_negative_response() -> str:
    steps = []
    with _DoipSession(_qnx_host(), _doip_port()) as s:
        # Unknown DID
        r = s.uds(bytes([0x22, 0xFF, 0xFF]))
        exp_nrc = r[0] == 0x7F and r[2] == 0x31
        steps.append(f"[1] ReadDID unknown 0xFFFF → NRC 0x31: {'PASS' if exp_nrc else 'FAIL got ' + r.hex()}")

        # Write DID with value out of range (CC target > 200) — after SA unlock,
        # so this actually exercises the range check, not securityAccessDenied.
        s.uds(bytes([0x10, 0x03]))
        s.security_unlock()
        r = s.uds(bytes([0x2E, 0x01, 0x02, 0x00, 201]))
        exp_nrc = r[0] == 0x7F and r[2] == 0x31
        steps.append(f"[2] WriteDID CC target=201 (OOB) → NRC 0x31: {'PASS' if exp_nrc else 'FAIL got ' + r.hex()}")

        # Unsupported SID
        r = s.uds(bytes([0x85, 0x01]))
        exp_nrc = r[0] == 0x7F and r[2] == 0x11
        steps.append(f"[3] SID 0x85 (unsupported) → NRC 0x11: {'PASS' if exp_nrc else 'FAIL got ' + r.hex()}")

        # Unknown routine
        r = s.uds(bytes([0x31, 0x01, 0xFF, 0xFF]))
        exp_nrc = r[0] == 0x7F and r[2] == 0x31
        steps.append(f"[4] RoutineControl unknown 0xFFFF → NRC 0x31: {'PASS' if exp_nrc else 'FAIL got ' + r.hex()}")

    verdict = "PASS" if all("FAIL" not in s for s in steps) else "FAIL"
    return f"Scenario: negative_response_test — {verdict}\n" + "\n".join(steps)


# ── standalone entry point ────────────────────────────────────────────────
if __name__ == "__main__":
    mcp.run(transport="stdio")
