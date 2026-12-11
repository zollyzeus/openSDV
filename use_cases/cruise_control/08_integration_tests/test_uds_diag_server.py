"""Integration tests for the cc_diag_server.py UDS / OBD-II / SOME-IP / Status-API.

Starts cc_diag_server as a subprocess, runs a full UDS session cycle, reads DIDs,
reads/clears DTCs, runs OBD-II Mode01/03, and queries the status API.
The server is started fresh for each test class and torn down afterwards.
"""
import json
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest

_SIM = Path(__file__).parent.parent / "10_simulation"
_SERVER = _SIM / "cc_diag_server.py"

UDS_PORT   = 14229
OBD_PORT   = 14230
API_PORT   = 8766
SOMEIP_PORT = 30501

CONNECT_TIMEOUT = 5.0   # seconds to wait for server to be ready


# ── helpers ───────────────────────────────────────────────────────────────────

def _wait_port(host: str, port: int, timeout: float = CONNECT_TIMEOUT) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            s = socket.create_connection((host, port), timeout=0.3)
            s.close()
            return True
        except OSError:
            time.sleep(0.2)
    return False


def _uds(sock: socket.socket, pdu: bytes) -> bytes:
    sock.sendall(struct.pack(">H", len(pdu)) + pdu)
    hdr = sock.recv(2)
    if len(hdr) < 2:
        return b""
    rlen = struct.unpack(">H", hdr)[0]
    return sock.recv(rlen)


def _api_get(endpoint: str) -> dict:
    s = socket.create_connection(("127.0.0.1", API_PORT), timeout=2.0)
    s.sendall(f"GET {endpoint} HTTP/1.0\r\n\r\n".encode())
    resp = b""
    while True:
        chunk = s.recv(4096)
        if not chunk:
            break
        resp += chunk
    s.close()
    body = resp.split(b"\r\n\r\n", 1)[-1]
    return json.loads(body)


# ── fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def diag_server():
    """Start cc_diag_server as a subprocess; yield; terminate."""
    proc = subprocess.Popen(
        [sys.executable, str(_SERVER)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert _wait_port("127.0.0.1", UDS_PORT), "cc_diag_server did not start (UDS port)"
    assert _wait_port("127.0.0.1", OBD_PORT), "cc_diag_server did not start (OBD port)"
    assert _wait_port("127.0.0.1", API_PORT), "cc_diag_server did not start (API port)"
    yield proc
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture
def uds_sock(diag_server):
    s = socket.create_connection(("127.0.0.1", UDS_PORT), timeout=3.0)
    s.settimeout(3.0)
    yield s
    s.close()


@pytest.fixture
def obd_sock(diag_server):
    s = socket.create_connection(("127.0.0.1", OBD_PORT), timeout=3.0)
    s.settimeout(3.0)
    yield s
    s.close()


# ── UDS session cycle ─────────────────────────────────────────────────────────

class TestUdsSessionCycle:
    def test_default_session(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x10, 0x01]))
        assert resp[0] == 0x50, f"Expected PosResp(10), got 0x{resp[0]:02X}"
        assert resp[1] == 0x01

    def test_extended_session(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x10, 0x03]))
        assert resp[0] == 0x50
        assert resp[1] == 0x03

    def test_tester_present(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x3E, 0x00]))
        assert resp[0] == 0x7E

    def test_ecu_reset_soft(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x11, 0x03]))
        assert resp[0] == 0x51


class TestUdsReadDID:
    def test_read_vin(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x22, 0xF1, 0x90]))
        assert resp[0] == 0x62
        assert resp[1] == 0xF1
        assert resp[2] == 0x90
        vin = resp[3:].decode("ascii", errors="replace")
        assert len(vin) == 17, f"VIN must be 17 chars, got {len(vin)}: {vin!r}"

    def test_read_sw_version(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x22, 0xF1, 0x95]))
        assert resp[0] == 0x62
        assert len(resp) >= 4

    def test_read_cc_state_did(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x22, 0xDA, 0x00]))
        assert resp[0] == 0x62
        assert resp[1:3] == bytes([0xDA, 0x00])

    def test_read_vehicle_speed(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x22, 0xDA, 0x01]))
        assert resp[0] == 0x62
        assert len(resp) >= 5   # DID 2B + 2B speed value

    def test_read_engine_temp(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x22, 0xDA, 0x10]))
        assert resp[0] == 0x62

    def test_read_unsupported_did_returns_nrc(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x22, 0xFF, 0xFF]))
        assert resp[0] == 0x7F  # NegativeResponse
        assert resp[1] == 0x22  # service 0x22
        # NRC 0x31 requestOutOfRange or 0x11 serviceNotSupported
        assert resp[2] in (0x11, 0x31), f"Unexpected NRC 0x{resp[2]:02X}"


class TestUdsSecurityAccess:
    def test_seed_key_cycle(self, uds_sock):
        # Switch to extended session first
        _uds(uds_sock, bytes([0x10, 0x03]))
        # Request seed
        resp = _uds(uds_sock, bytes([0x27, 0x01]))
        assert resp[0] == 0x67
        assert resp[1] == 0x01
        seed = resp[2:]
        assert len(seed) >= 2
        # XOR-demo key
        key = bytes(b ^ 0xAA for b in seed)
        resp2 = _uds(uds_sock, bytes([0x27, 0x02]) + key)
        assert resp2[0] == 0x67, f"Security access failed: {resp2.hex()}"
        assert resp2[1] == 0x02


class TestUdsDtcManagement:
    def test_read_dtc_no_active(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x19, 0x02, 0xFF]))
        assert resp[0] == 0x59
        assert resp[1] == 0x02

    def test_clear_dtc(self, uds_sock):
        resp = _uds(uds_sock, bytes([0x14, 0xFF, 0xFF, 0xFF]))
        assert resp[0] == 0x54

    def test_read_dtc_after_clear(self, uds_sock):
        _uds(uds_sock, bytes([0x14, 0xFF, 0xFF, 0xFF]))
        resp = _uds(uds_sock, bytes([0x19, 0x02, 0xFF]))
        assert resp[0] == 0x59
        # Should have no DTC records (response = 59 02 FF, 3 bytes)
        assert len(resp) == 3, f"Expected empty DTC list, got {len(resp)} bytes"


# ── OBD-II ───────────────────────────────────────────────────────────────────

class TestObdii:
    def _obd(self, sock, mode: int, pid: int) -> bytes:
        sock.sendall(struct.pack(">H", 2) + bytes([mode, pid]))
        hdr = sock.recv(2)
        rlen = struct.unpack(">H", hdr)[0]
        return sock.recv(rlen)

    def test_mode01_speed(self, obd_sock):
        resp = self._obd(obd_sock, 0x01, 0x0D)
        assert resp[0] == 0x41  # positive response mode 01
        assert resp[1] == 0x0D
        assert len(resp) >= 3

    def test_mode01_rpm(self, obd_sock):
        resp = self._obd(obd_sock, 0x01, 0x0C)
        assert resp[0] == 0x41
        assert resp[1] == 0x0C
        assert len(resp) >= 4   # RPM is 2 bytes

    def test_mode01_coolant(self, obd_sock):
        resp = self._obd(obd_sock, 0x01, 0x05)
        assert resp[0] == 0x41
        assert resp[1] == 0x05
        assert len(resp) >= 3

    def test_mode03_read_dtcs(self, obd_sock):
        resp = self._obd(obd_sock, 0x03, 0x00)
        assert resp[0] == 0x43  # mode03 response

    def test_mode04_clear_dtcs(self, obd_sock):
        resp = self._obd(obd_sock, 0x04, 0x00)
        assert resp[0] == 0x44  # clear DTCs response


# ── Status API ────────────────────────────────────────────────────────────────

class TestStatusApi:
    def test_ecu_endpoint(self, diag_server):
        data = _api_get("/ecu")
        assert isinstance(data, dict)
        expected_keys = {"v_speed", "set_speed", "cc_state", "rpm"}
        assert expected_keys <= data.keys(), f"Missing keys: {expected_keys - data.keys()}"

    def test_dtcs_endpoint(self, diag_server):
        data = _api_get("/dtcs")
        assert isinstance(data, (dict, list))

    def test_calib_endpoint(self, diag_server):
        data = _api_get("/calib")
        assert isinstance(data, dict)
        expected = {"Kp", "Ki", "Kd", "cc_min_speed", "cc_max_speed"}
        assert expected <= data.keys(), f"Missing calib keys: {expected - data.keys()}"
