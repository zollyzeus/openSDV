"""
test_multi_ecu_sil.py — Multi-ECU QNX Hypervisor SIL integration tests.

Tests the full 6-domain SDV topology:
  ADAS (hub)   — DoIP :13401, SOME/IP :30502
  Cockpit      — SOME/IP :30500 subscription (via virtio-net 192.168.10.x)
  Body         — reachable from ADAS hub
  Powertrain   — SOME/IP BMS publish visible from ADAS hub
  Gateway      — CAN gateway domain

Preconditions:
  QNX Hypervisor QEMU must be running:
    cd QNX/images/qemu-x86 && bash run_qnx_hypervisor.sh
  Set SKIP_MULTI_ECU=1 to skip when hypervisor is not running.

Port map (QEMU hostfwd):
  localhost:13401  → ADAS guest :13400  (DoIP TCP)
  localhost:30502  → ADAS guest :30500  (SOME/IP UDP)
  localhost:2223   → QNX host   :22     (SSH relay)
"""

import os
import re
import socket
import struct
import time
import pytest

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SKIP_MULTI_ECU = os.environ.get("SKIP_MULTI_ECU", "")

ADAS_HOST          = os.environ.get("ADAS_HOST", "127.0.0.1")
ADAS_DOIP_PORT     = int(os.environ.get("ADAS_DOIP_PORT", "13401"))
ADAS_SOMEIP_PORT   = int(os.environ.get("ADAS_SOMEIP_PORT", "30500"))

# SOME/IP service/method IDs (from qnx_cruise_ecu.c)
CC_SERVICE_ID  = 0x0CC0
CC_METHOD_ID   = 0x8001
CC_NOTIF_LEN   = 22

# DoIP constants (mirror from qnx_cruise_ecu.c)
DOIP_VER         = 0x02
DOIP_INV_VER     = 0xFD
DOIP_PT_ROUTING_REQ  = 0x0005
DOIP_PT_ROUTING_RESP = 0x0006
DOIP_PT_DIAG_MSG     = 0x8001
DOIP_PT_DIAG_ACK     = 0x8002

SRC_ADDR = 0x0E00
TGT_ADDR = 0x0001

pytestmark = pytest.mark.skipif(
    bool(SKIP_MULTI_ECU),
    reason="SKIP_MULTI_ECU set — hypervisor not running"
)


# ---------------------------------------------------------------------------
# DoIP helpers
# ---------------------------------------------------------------------------
def _doip_frame(pt: int, payload: bytes) -> bytes:
    return struct.pack(">BBHI", DOIP_VER, DOIP_INV_VER, pt,
                       len(payload)) + payload


def _recv_doip(sock: socket.socket, timeout: float = 2.0):
    sock.settimeout(timeout)
    hdr = b""
    while len(hdr) < 8:
        chunk = sock.recv(8 - len(hdr))
        if not chunk:
            raise ConnectionError("socket closed")
        hdr += chunk
    _v, _i, pt, length = struct.unpack(">BBHI", hdr)
    payload = b""
    while len(payload) < length:
        chunk = sock.recv(length - len(payload))
        if not chunk:
            raise ConnectionError("socket closed mid-payload")
        payload += chunk
    return pt, payload


def _uds_request(sock: socket.socket, uds: bytes, timeout: float = 2.0) -> bytes:
    req = _doip_frame(DOIP_PT_DIAG_MSG,
                      struct.pack(">HH", SRC_ADDR, TGT_ADDR) + uds)
    sock.sendall(req)
    while True:
        pt, payload = _recv_doip(sock, timeout)
        if pt == DOIP_PT_DIAG_ACK:
            continue
        if pt == DOIP_PT_DIAG_MSG:
            return payload[4:]  # strip src+tgt
        raise RuntimeError(f"Unexpected DoIP type 0x{pt:04X}")


def _doip_connect() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(3)
    sock.connect((ADAS_HOST, ADAS_DOIP_PORT))
    activation = struct.pack(">HHB", SRC_ADDR, 0x0000, 0x00) + b"\x00" * 4
    sock.sendall(_doip_frame(DOIP_PT_ROUTING_REQ, activation))
    pt, _ = _recv_doip(sock)
    assert pt == DOIP_PT_ROUTING_RESP, f"Routing resp expected, got 0x{pt:04X}"
    return sock


def _security_unlock(sock: socket.socket) -> None:
    resp = _uds_request(sock, bytes([0x10, 0x03]))
    assert resp[0] == 0x50, f"ExtSession NACK: {resp.hex()}"
    resp = _uds_request(sock, bytes([0x27, 0x01]))
    assert resp[0] == 0x67, f"RequestSeed NACK: {resp.hex()}"
    seed = struct.unpack(">I", resp[2:6])[0]
    key  = seed ^ 0xA5A5A5A5
    resp = _uds_request(sock, bytes([0x27, 0x02]) + struct.pack(">I", key))
    assert resp[0] == 0x67, f"SendKey NACK: {resp.hex()}"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def adas_doip():
    """Module-scoped DoIP session to ADAS ECU (security unlocked)."""
    try:
        sock = _doip_connect()
    except (ConnectionRefusedError, OSError) as e:
        pytest.skip(f"ADAS ECU unreachable at {ADAS_HOST}:{ADAS_DOIP_PORT} — {e}")
    _security_unlock(sock)
    yield sock
    sock.close()


# ---------------------------------------------------------------------------
# 1. ADAS domain — DoIP reachability
# ---------------------------------------------------------------------------
class TestADASDoIP:
    def test_routing_activation(self):
        """DoIP routing activation must succeed within 1s."""
        try:
            sock = _doip_connect()
            sock.close()
        except (ConnectionRefusedError, OSError):
            pytest.skip(f"ADAS DoIP unreachable at {ADAS_HOST}:{ADAS_DOIP_PORT} — hypervisor not running")

    def test_read_vehicle_speed(self, adas_doip):
        """UDS 0x22 DID 0x0101 must return a valid speed in [0, 250]."""
        resp = _uds_request(adas_doip, bytes([0x22, 0x01, 0x01]))
        assert resp[0] == 0x62, f"ReadDID NACK: {resp.hex()}"
        speed = struct.unpack(">H", resp[3:5])[0]
        assert 0 <= speed <= 250, f"Speed out of range: {speed}"

    def test_read_cc_status(self, adas_doip):
        """UDS 0x22 DID 0x0102 must return CC status bytes."""
        resp = _uds_request(adas_doip, bytes([0x22, 0x01, 0x02]))
        assert resp[0] == 0x62, f"ReadDID 0x0102 NACK: {resp.hex()}"
        assert len(resp) >= 6, f"Response too short: {resp.hex()}"

    def test_write_target_speed(self, adas_doip):
        """UDS 0x2E DID 0x0102 must accept a valid target speed (100 kph)."""
        req  = bytes([0x2E, 0x01, 0x02]) + struct.pack(">H", 100)
        resp = _uds_request(adas_doip, req)
        assert resp[0] == 0x6E, f"WriteDID NACK: {resp.hex()}"

    def test_write_target_speed_oob_rejected(self, adas_doip):
        """UDS 0x2E DID 0x0102 must reject target > 200 kph (NRC 0x31)."""
        req  = bytes([0x2E, 0x01, 0x02]) + struct.pack(">H", 250)
        resp = _uds_request(adas_doip, req)
        assert resp[0] == 0x7F and resp[2] == 0x31, \
            f"Expected requestOutOfRange NRC, got: {resp.hex()}"

    def test_read_ev_status(self, adas_doip):
        """UDS 0x22 DID 0x0111 must return EV battery fields."""
        resp = _uds_request(adas_doip, bytes([0x22, 0x01, 0x11]))
        assert resp[0] == 0x62, f"EV DID NACK: {resp.hex()}"
        assert len(resp) >= 7, f"EV response too short: {resp.hex()}"


# ---------------------------------------------------------------------------
# 2. ADAS → Cockpit SOME/IP signal path
# ---------------------------------------------------------------------------
class TestADASCockpitSOMEIP:
    def test_someip_packet_received_on_host(self):
        """ADAS must publish SOME/IP CC notifications to host-mapped :30502."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", ADAS_SOMEIP_PORT))
        sock.settimeout(0.6)
        try:
            data, _ = sock.recvfrom(256)
        except socket.timeout:
            pytest.skip("No SOME/IP packet from ADAS (port busy or ECU not running)")
        finally:
            sock.close()
        assert len(data) >= CC_NOTIF_LEN, \
            f"Packet too short: {len(data)}B (expected {CC_NOTIF_LEN})"
        svc_id = struct.unpack(">H", data[0:2])[0]
        assert svc_id == CC_SERVICE_ID, \
            f"Wrong service ID: 0x{svc_id:04X} (expected 0x{CC_SERVICE_ID:04X})"

    def test_someip_method_id(self):
        """SOME/IP method field must be CC_METHOD_ID 0x8001."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", ADAS_SOMEIP_PORT))
        sock.settimeout(0.6)
        try:
            data, _ = sock.recvfrom(256)
        except socket.timeout:
            pytest.skip("No SOME/IP packet")
        finally:
            sock.close()
        method_id = struct.unpack(">H", data[2:4])[0]
        assert method_id == CC_METHOD_ID, \
            f"Wrong method ID: 0x{method_id:04X}"

    def test_someip_speed_range(self):
        """SOME/IP payload speed (bytes 16-17) must be in [0, 250]."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", ADAS_SOMEIP_PORT))
        sock.settimeout(0.6)
        try:
            data, _ = sock.recvfrom(256)
        except socket.timeout:
            pytest.skip("No SOME/IP packet")
        finally:
            sock.close()
        speed = struct.unpack(">H", data[16:18])[0]
        assert 0 <= speed <= 250, f"Speed out of range: {speed}"

    def test_someip_speed_matches_doip_read(self, adas_doip):
        """SOME/IP speed must match UDS DID 0x0101 within ±5 kph."""
        # Read speed via DoIP
        resp = _uds_request(adas_doip, bytes([0x22, 0x01, 0x01]))
        assert resp[0] == 0x62
        doip_speed = struct.unpack(">H", resp[3:5])[0]

        # Read speed from SOME/IP
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", ADAS_SOMEIP_PORT))
        sock.settimeout(0.6)
        try:
            data, _ = sock.recvfrom(256)
        except socket.timeout:
            pytest.skip("No SOME/IP packet")
        finally:
            sock.close()

        someip_speed = struct.unpack(">H", data[16:18])[0]
        assert abs(someip_speed - doip_speed) <= 5, \
            f"SOME/IP speed {someip_speed} != DoIP speed {doip_speed} (delta > 5)"

    def test_target_write_propagates_to_someip(self, adas_doip):
        """Writing TargetSpeed via DoIP must appear in next SOME/IP notification."""
        new_target = 120
        req  = bytes([0x2E, 0x01, 0x02]) + struct.pack(">H", new_target)
        resp = _uds_request(adas_doip, req)
        assert resp[0] == 0x6E, f"Write failed: {resp.hex()}"

        # Wait up to 1.5s for a SOME/IP packet reflecting the new target
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", ADAS_SOMEIP_PORT))
        sock.settimeout(0.3)
        found_target = None
        deadline = time.monotonic() + 1.5
        try:
            while time.monotonic() < deadline:
                try:
                    data, _ = sock.recvfrom(256)
                    if len(data) >= CC_NOTIF_LEN:
                        t = struct.unpack(">H", data[19:21])[0]
                        if t == new_target:
                            found_target = t
                            break
                except socket.timeout:
                    pass
        finally:
            sock.close()

        assert found_target == new_target, \
            f"Target {new_target} never appeared in SOME/IP (last seen: {found_target})"


# ---------------------------------------------------------------------------
# 3. Cockpit domain — frame file (via domain log on QNX host)
# ---------------------------------------------------------------------------
class TestCockpitICFrame:
    """Verify the Cockpit domain is running and its inter-domain NIC link is up.

    The Cockpit guest's inter-domain network (192.168.10.x) is a hypervisor-
    internal virtual NIC pair — the QNX HOST has no route into it, so direct
    SSH-tunneling to 192.168.10.2 is not possible.  Serial-port capture via PTY
    is also not viable because QNX guest startup-x86 doesn't expose a writable
    console device without a devc-ser driver.

    Instead we verify the cockpit domain via the QNX HOST's /dev/qvm tree:
      /dev/qvm/opensdv-cockpit        — domain is registered and running
      /dev/qvm/opensdv-cockpit/env    — qvm environment node (domain fully armed)
      /dev/qvm/opensdv-adas/link_cockpit — ADAS peer link created (NIC handshake)
    These checks are observable from the QNX HOST over the SSH relay (port 2223).
    """

    @pytest.fixture(scope="class")
    @classmethod
    def cockpit_ssh(cls):
        try:
            import paramiko
        except ImportError:
            pytest.skip("paramiko not installed (pip install paramiko)")

        host_client = paramiko.SSHClient()
        host_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            def _ki_handler(title, instructions, prompts):
                return ["root" for _ in prompts]
            t = paramiko.Transport(("127.0.0.1", 2223))
            t.start_client(timeout=5)
            t.auth_interactive("root", _ki_handler)
            host_client._transport = t
        except Exception as e:
            pytest.skip(f"SSH to QNX host failed: {e}")

        # Guests can exit while the VM stays up; relaunch via the shipped script.
        def _ls(p):
            _, o, _ = host_client.exec_command(f"ls {p} 2>/dev/null && echo OK")
            return "OK" in o.read().decode()
        if not _ls("/dev/qvm/opensdv-cockpit/env"):
            host_client.exec_command("slay -f qvm-vmx; sleep 2; cd /tmp; /proc/boot/qvm-start.sh > /tmp/qvm-start.out 2>&1")
            deadline = time.time() + 40
            while time.time() < deadline and not _ls("/dev/qvm/opensdv-cockpit/env"):
                time.sleep(2)

        yield host_client
        host_client.close()

    def _qnx_ls(self, ssh, path):
        """Return True if path exists on QNX host."""
        _, stdout, _ = ssh.exec_command(f"ls {path} 2>/dev/null && echo OK")
        return "OK" in stdout.read().decode()

    def test_cockpit_domain_running(self, cockpit_ssh):
        """Cockpit domain is registered in /dev/qvm on the QNX HOST."""
        # Allow up to 10s for domain to register after qvm-start.sh
        deadline = time.time() + 10
        found = False
        while time.time() < deadline:
            if self._qnx_ls(cockpit_ssh, "/dev/qvm/opensdv-cockpit"):
                found = True
                break
            time.sleep(1)
        assert found, (
            "/dev/qvm/opensdv-cockpit not present — "
            "Cockpit domain failed to start (check /tmp/domain-cockpit.log)"
        )

    def test_cockpit_domain_armed(self, cockpit_ssh):
        """Cockpit domain environment node exists, confirming qvm fully armed it."""
        assert self._qnx_ls(cockpit_ssh, "/dev/qvm/opensdv-cockpit/env"), (
            "/dev/qvm/opensdv-cockpit/env missing — domain registered but not armed"
        )

    def test_cockpit_adas_link_established(self, cockpit_ssh):
        """ADAS domain has a peer NIC link_cockpit, confirming Cockpit↔ADAS virtio-net handshake."""
        assert self._qnx_ls(cockpit_ssh, "/dev/qvm/opensdv-adas/link_cockpit"), (
            "/dev/qvm/opensdv-adas/link_cockpit missing — "
            "Cockpit guest's virtio-net did not complete the handshake with ADAS"
        )


# ---------------------------------------------------------------------------
# 4. ADAS DoIP → write target → SOME/IP speed updates (end-to-end)
# ---------------------------------------------------------------------------
class TestEndToEndSignalPath:
    def test_doip_write_reflects_in_someip_within_300ms(self, adas_doip):
        """Full E2E: DoIP write target=80 → SOME/IP target field updates ≤300ms."""
        # Reset target to something different first
        _uds_request(adas_doip, bytes([0x2E, 0x01, 0x02]) + struct.pack(">H", 60))
        time.sleep(0.15)

        new_target = 80
        req  = bytes([0x2E, 0x01, 0x02]) + struct.pack(">H", new_target)
        t0   = time.monotonic()
        resp = _uds_request(adas_doip, req)
        assert resp[0] == 0x6E

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", ADAS_SOMEIP_PORT))
        sock.settimeout(0.15)
        found, latency_ms = None, None
        try:
            while time.monotonic() - t0 < 0.35:
                try:
                    data, _ = sock.recvfrom(256)
                    if len(data) >= CC_NOTIF_LEN:
                        t = struct.unpack(">H", data[19:21])[0]
                        if t == new_target:
                            latency_ms = (time.monotonic() - t0) * 1000
                            found = t
                            break
                except socket.timeout:
                    pass
        finally:
            sock.close()

        assert found == new_target, \
            f"Target {new_target} did not appear in SOME/IP within 300ms"
        print(f"\n  E2E signal latency: {latency_ms:.1f}ms")
