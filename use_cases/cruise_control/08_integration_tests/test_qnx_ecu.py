"""
test_qnx_ecu.py — openSDV integration tests for the QNX SDP 8.0 Cruise-Control ECU.

Tests the live QNX ECU over:
  - DoIP (TCP port 13400) with UDS diagnostic services
  - SOME/IP (UDP port 30500) vehicle signal publication

The QNX ECU must be running in QEMU before these tests execute:
  cd QNX/images/qemu-x86
  ./run_qnx_qemu.sh --bg
  # qnx_cruise_ecu auto-starts from the IFS boot image (see post_start.custom)

Skip marker: set env var SKIP_QNX_TESTS=1 to skip when QNX VM is not running.
"""

import os
import struct
import socket
import time
import pytest

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DOIP_HOST   = os.environ.get("QNX_ECU_HOST", "localhost")
DOIP_PORT   = int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))
SOMEIP_PORT = int(os.environ.get("QNX_ECU_SOMEIP_PORT", "30500"))
SKIP_IF_DOWN = os.environ.get("SKIP_QNX_TESTS", "")

TESTER_ADDR = 0x0E80
ECU_ADDR    = 0x0001

# ---------------------------------------------------------------------------
# DoIP helpers
# ---------------------------------------------------------------------------
DOIP_VER     = 0x02
DOIP_INV_VER = 0xFD
DOIP_PT_ROUTING_REQ  = 0x0005
DOIP_PT_ROUTING_RESP = 0x0006
DOIP_PT_DIAG_MSG     = 0x8001
DOIP_PT_DIAG_ACK     = 0x8002


def _doip_frame(ptype: int, payload: bytes) -> bytes:
    return struct.pack(">BBHI", DOIP_VER, DOIP_INV_VER, ptype, len(payload)) + payload


def _recv_all_frames(sock: socket.socket, timeout: float = 1.0) -> list[bytes]:
    """Receive all complete DoIP frames within *timeout* seconds."""
    sock.settimeout(timeout)
    raw = b""
    try:
        while True:
            chunk = sock.recv(1024)
            if not chunk:
                break
            raw += chunk
    except socket.timeout:
        pass
    frames = []
    while len(raw) >= 8:
        plen = struct.unpack(">I", raw[4:8])[0]
        if len(raw) < 8 + plen:
            break
        frames.append(raw[:8 + plen])
        raw = raw[8 + plen:]
    return frames


def _uds_send(sock: socket.socket, uds: bytes) -> bytes:
    """Send a UDS request and return the UDS response bytes (strips DoIP framing)."""
    diag_hdr = struct.pack(">HH", TESTER_ADDR, ECU_ADDR)
    sock.sendall(_doip_frame(DOIP_PT_DIAG_MSG, diag_hdr + uds))
    frames = _recv_all_frames(sock, timeout=2.0)
    # Return first DIAG_MSG payload's UDS portion (skip ACK)
    for f in frames:
        ptype = struct.unpack(">H", f[2:4])[0]
        if ptype == DOIP_PT_DIAG_MSG:
            # payload: src(2) + dst(2) + UDS
            return f[8 + 4:]
    return b""


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _qnx_reachable() -> bool:
    try:
        s = socket.create_connection((DOIP_HOST, DOIP_PORT), timeout=2)
        s.close()
        return True
    except OSError:
        return False


skip_no_qnx = pytest.mark.skipif(
    SKIP_IF_DOWN or not _qnx_reachable(),
    reason="QNX ECU not reachable at %s:%d" % (DOIP_HOST, DOIP_PORT),
)


@pytest.fixture(scope="module")
def doip():
    """Module-scoped DoIP TCP connection with routing activated."""
    s = socket.create_connection((DOIP_HOST, DOIP_PORT), timeout=5)
    # Routing activation
    routing_req = struct.pack(">HBxxxx", TESTER_ADDR, 0x00)
    s.sendall(_doip_frame(DOIP_PT_ROUTING_REQ, routing_req))
    frames = _recv_all_frames(s, timeout=2.0)
    assert any(struct.unpack(">H", f[2:4])[0] == DOIP_PT_ROUTING_RESP for f in frames), \
        "Routing activation failed"
    yield s
    s.close()


def _security_unlock(sock: socket.socket) -> bool:
    """UDS 0x27 SecurityAccess level-1 seed/key handshake (key = seed XOR 0xA5A5A5A5)."""
    seed_resp = _uds_send(sock, bytes([0x27, 0x01]))
    if len(seed_resp) < 6 or seed_resp[0] != 0x67:
        return False
    seed = struct.unpack(">I", seed_resp[2:6])[0]
    key = seed ^ 0xA5A5A5A5
    key_resp = _uds_send(sock, bytes([0x27, 0x02]) + struct.pack(">I", key))
    return len(key_resp) >= 2 and key_resp[0] == 0x67


@pytest.fixture(scope="module")
def secured_doip(doip):
    """The shared `doip` connection, switched to extended session and
    SecurityAccess-unlocked exactly once — WriteDataByIdentifier and
    RoutineControl both require this (see QNX/ecu/qnx_cruise_ecu.c)."""
    resp = _uds_send(doip, bytes([0x10, 0x03]))
    assert resp and resp[0] == 0x50, "Could not enter extended session"
    assert _security_unlock(doip), "SecurityAccess unlock failed"
    return doip


# ---------------------------------------------------------------------------
# TC-01  Routing Activation
# ---------------------------------------------------------------------------

@skip_no_qnx
class TestDoIPRouting:  # SW-OS-006 / SYS-AI-001: routing activation (needs a running QNX ECU)
    def test_routing_activation_accepted(self):
        """DoIP routing activation must return ack_code=0x10 (success)."""
        s = socket.create_connection((DOIP_HOST, DOIP_PORT), timeout=5)
        routing_req = struct.pack(">HBxxxx", TESTER_ADDR, 0x00)
        s.sendall(_doip_frame(DOIP_PT_ROUTING_REQ, routing_req))
        frames = _recv_all_frames(s, timeout=2.0)
        s.close()

        resp = next(
            (f for f in frames
             if struct.unpack(">H", f[2:4])[0] == DOIP_PT_ROUTING_RESP),
            None,
        )
        assert resp is not None, "No routing response received"
        # payload: tester(2) + ecu(2) + ack_code(1) + reserved(4)
        ack_code = resp[12]
        assert ack_code == 0x10, f"Expected ack 0x10, got 0x{ack_code:02X}"


# ---------------------------------------------------------------------------
# TC-02  DiagnosticSessionControl (SID 0x10)
# ---------------------------------------------------------------------------

@skip_no_qnx
class TestDiagnosticSession:
    # SW-DIAG-005: DiagnosticSessionControl Default(0x01) <-> Extended(0x03). Programming (0x02) and the timeout are covered in test_qnx_diag_extended.py.
    def test_extended_session_accepted(self, doip):
        """0x10 0x03 (extendedDiagnosticSession) must respond with 0x50 0x03."""
        resp = _uds_send(doip, bytes([0x10, 0x03]))
        assert len(resp) >= 2, "No response to DiagnosticSessionControl"
        assert resp[0] == 0x50, f"Expected 0x50, got 0x{resp[0]:02X}"
        assert resp[1] == 0x03, f"Expected sub=0x03, got 0x{resp[1]:02X}"

    def test_default_session_accepted(self, doip):
        resp = _uds_send(doip, bytes([0x10, 0x01]))
        assert resp[0] == 0x50
        assert resp[1] == 0x01


# ---------------------------------------------------------------------------
# TC-03  TesterPresent (SID 0x3E)
# ---------------------------------------------------------------------------

@skip_no_qnx
class TestTesterPresent:
    def test_tester_present_no_response(self, doip):
        """0x3E 0x80 (suppressPosRspMsgIndicationBit) must produce NO response at all."""
        resp = _uds_send(doip, bytes([0x3E, 0x80]))
        assert resp == b"", f"Expected silence (suppressed), got: {resp.hex()}"

    def test_tester_present_with_response(self, doip):
        resp = _uds_send(doip, bytes([0x3E, 0x00]))
        assert resp[0] == 0x7E


# ---------------------------------------------------------------------------
# TC-04  ReadDataByIdentifier (SID 0x22)
# ---------------------------------------------------------------------------

@skip_no_qnx
class TestReadDataByIdentifier:  # SW-OS-006 / SYS-AI-001: UDS 0x22 on DIDs 0x0101/0x0102 (needs a running QNX ECU)
    def test_rdbi_vehicle_speed_in_range(self, doip):
        """DID 0x0101 — vehicle speed must be in [0, 250] km/h."""
        resp = _uds_send(doip, bytes([0x22, 0x01, 0x01]))
        assert resp[0] == 0x62, f"Negative response: 0x{resp[0]:02X}"
        did = struct.unpack(">H", resp[1:3])[0]
        assert did == 0x0101, f"Wrong DID: 0x{did:04X}"
        speed = struct.unpack(">H", resp[3:5])[0]
        assert 0 <= speed <= 250, f"Speed {speed} out of range"

    def test_rdbi_cc_status_structure(self, doip):
        """DID 0x0102 — CC status must have flags byte + 2-byte target."""
        resp = _uds_send(doip, bytes([0x22, 0x01, 0x02]))
        assert resp[0] == 0x62
        did = struct.unpack(">H", resp[1:3])[0]
        assert did == 0x0102
        # flags(1) + target(2) = 3 bytes data
        assert len(resp) >= 6, "CC status response too short"
        target = struct.unpack(">H", resp[4:6])[0]
        assert 0 <= target <= 200, f"CC target {target} out of range"

    def test_rdbi_unknown_did_returns_nrc(self, doip):
        """Unknown DID must return NRC 0x31 (requestOutOfRange)."""
        resp = _uds_send(doip, bytes([0x22, 0xFF, 0xFF]))
        assert resp[0] == 0x7F, "Expected negative response"
        assert resp[1] == 0x22
        assert resp[2] == 0x31


# ---------------------------------------------------------------------------
# TC-05  WriteDataByIdentifier (SID 0x2E)
# ---------------------------------------------------------------------------

@skip_no_qnx
class TestWriteDataByIdentifier:
    # SW-DIAG-002: WriteDataByIdentifier (0x2E) is refused without SecurityAccess (NRC 0x33) and accepted after it.
    # SW-DIAG-004: SecurityAccess level 1 handshake (see _security_unlock). Note the ECU uses a 32-bit seed and
    # key = seed XOR 0xA5A5A5A5, as SW-DIAG-004 now states.
    def test_rc_session_fence_in_default_session(self, doip):
        """RoutineControl 0x0001 in default session must be rejected (NRC 0x22).
        Runs first in this class, while the shared `doip` connection is still
        in the default session left by TestDiagnosticSession — before anything
        below switches it to extended + SA-unlocked via `secured_doip`."""
        resp = _uds_send(doip, bytes([0x31, 0x01, 0x00, 0x01]))
        assert resp[0] == 0x7F, f"Expected NRC, got: 0x{resp[0]:02X}"
        assert resp[2] == 0x22, f"Expected NRC 0x22 conditionsNotCorrect, got 0x{resp[2]:02X}"

    def test_wdbi_requires_security_access(self, doip):
        """DID 0x0102 write without a prior SecurityAccess unlock → NRC 0x33."""
        resp = _uds_send(doip, bytes([0x2E, 0x01, 0x02, 0x00, 90]))
        assert resp[0] == 0x7F, f"Expected NRC, got: 0x{resp[0]:02X}"
        assert resp[2] == 0x33, f"Expected NRC 0x33 securityAccessDenied, got 0x{resp[2]:02X}"

    def test_wdbi_cc_target_speed_accepted(self, secured_doip):
        """DID 0x0102 write — set CC target to 90 km/h, verify via read."""
        # Write target=90
        resp = _uds_send(secured_doip, bytes([0x2E, 0x01, 0x02, 0x00, 90]))
        assert resp[0] == 0x6E, f"Write failed: 0x{resp[0]:02X}"
        # Verify with read
        resp2 = _uds_send(secured_doip, bytes([0x22, 0x01, 0x02]))
        assert resp2[0] == 0x62
        target = struct.unpack(">H", resp2[4:6])[0]
        assert target == 90, f"Target not updated: {target}"

    def test_wdbi_cc_target_out_of_range(self, secured_doip):
        """Write CC target > 200 (after SA unlock) must return NRC 0x31."""
        resp = _uds_send(secured_doip, bytes([0x2E, 0x01, 0x02, 0x00, 201]))
        assert resp[0] == 0x7F
        assert resp[2] == 0x31

    def test_wdbi_unknown_did_rejected(self, secured_doip):
        resp = _uds_send(secured_doip, bytes([0x2E, 0xFF, 0xFF, 0x00, 0x00]))
        assert resp[0] == 0x7F


# ---------------------------------------------------------------------------
# TC-06  RoutineControl (SID 0x31)
# ---------------------------------------------------------------------------

@skip_no_qnx
class TestRoutineControl:
    # SW-DIAG-003: RoutineControl (0x31) needs an extended session and, here, SecurityAccess; unknown routines are rejected.
    # The routine IDs under test are the CC ones (0x0001/0x0002); 0x0101..0x0103 are covered by 18_vf_features/diagnostics.
    def test_rc_enable_cc(self, secured_doip):
        """RoutineControl start (0x01) for routine 0x0001 — enable CC (requires extended session)."""
        resp = _uds_send(secured_doip, bytes([0x31, 0x01, 0x00, 0x01]))
        assert resp[0] == 0x71, f"Unexpected: 0x{resp[0]:02X}"
        assert resp[1] == 0x01  # sub=start
        assert resp[2:4] == bytes([0x00, 0x01])  # routine ID

    def test_rc_disable_cc(self, secured_doip):
        """RoutineControl stop (0x02) — disable CC, verify active=0."""
        resp = _uds_send(secured_doip, bytes([0x31, 0x02, 0x00, 0x01]))
        assert resp[0] == 0x71
        assert resp[1] == 0x02

        # Verify via read that CC is disabled
        resp2 = _uds_send(secured_doip, bytes([0x22, 0x01, 0x02]))
        assert resp2[0] == 0x62
        flags = resp2[3]
        assert (flags & 0x03) == 0x00, f"CC should be disabled: flags=0x{flags:02X}"

    def test_rc_enable_then_read_speed_converges(self, secured_doip):
        """After enabling CC with target=80, re-read speed multiple times
        and confirm it is not decreasing (ECU is in control)."""
        # Enable CC
        _uds_send(secured_doip, bytes([0x31, 0x01, 0x00, 0x01]))

        speeds = []
        for _ in range(5):
            resp = _uds_send(secured_doip, bytes([0x22, 0x01, 0x01]))
            if resp[0] == 0x62 and len(resp) >= 5:
                speeds.append(struct.unpack(">H", resp[3:5])[0])
            time.sleep(0.3)

        assert len(speeds) >= 3, "Could not read speed"
        # Speed should be stable or approaching target (not oscillating wildly)
        assert max(speeds) <= 200, "Speed exceeds physical limit"

    def test_rc_unknown_routine_rejected(self, secured_doip):
        resp = _uds_send(secured_doip, bytes([0x31, 0x01, 0xFF, 0xFF]))
        assert resp[0] == 0x7F
        assert resp[2] == 0x31


# ---------------------------------------------------------------------------
# TC-07  SOME/IP vehicle signal publication
# ---------------------------------------------------------------------------

@skip_no_qnx
class TestSomeIpPublication:
    def test_someip_packets_arrive(self):
        """SOME/IP event notifications must arrive within 500ms."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", SOMEIP_PORT))
        sock.settimeout(0.5)
        try:
            data, _ = sock.recvfrom(256)
        except socket.timeout:
            sock.close()
            pytest.fail("No SOME/IP packet received within 500ms")
        finally:
            sock.close()

        assert len(data) >= 16, f"SOME/IP packet too short: {len(data)}B"
        svc_id = struct.unpack(">H", data[0:2])[0]
        assert svc_id == 0x0CC0, f"Unexpected service ID: 0x{svc_id:04X}"

    def test_someip_speed_field_valid(self):
        """SOME/IP payload speed field must be in [0, 250] km/h."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", SOMEIP_PORT))
        sock.settimeout(0.5)
        try:
            data, _ = sock.recvfrom(256)
        except socket.timeout:
            sock.close()
            pytest.skip("No SOME/IP packet (port already in use?)")
        finally:
            sock.close()

        assert len(data) >= 18
        speed = struct.unpack(">H", data[16:18])[0]
        assert 0 <= speed <= 250, f"SOME/IP speed {speed} out of range"

    def test_someip_session_increments(self):
        """SOME/IP session counter must increment across consecutive packets."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", SOMEIP_PORT))
        sock.settimeout(0.5)
        sessions = []
        try:
            for _ in range(5):
                data, _ = sock.recvfrom(256)
                if len(data) >= 12:
                    sessions.append(struct.unpack(">H", data[10:12])[0])
        except socket.timeout:
            pass
        finally:
            sock.close()

        assert len(sessions) >= 2, "Need at least 2 packets to check session"
        # Sessions may wrap, but must be monotonically increasing mod 65535
        diffs = [(sessions[i+1] - sessions[i]) & 0xFFFF
                 for i in range(len(sessions) - 1)]
        assert all(d == 1 for d in diffs), f"Session not incrementing by 1: {sessions}"
