"""
conftest.py — shared fixtures for IC VF pytest test modules.

Transport fixtures (correct signal paths — no HTTP/ic_panel):
  canbus      — SocketCAN vcan0 (python-can)
  dbc         — parsed DBC for encode/decode (cantools)
  someip_sub  — UDP multicast 239.0.0.1:30490 for SOME/IP services
  qmp         — QEMU QMP socket for framebuffer access

Helper functions:
  send_can(bus, arb_id, data)
  can_recv_signal(bus, db, msg_name, sig_name, timeout)
  someip_recv(sock, service_id, timeout)
  qmp_read_fb(qmp_sock, tmpfile)
  fb_region(data, x, y, w, h)
  zone_pixels(data, zone)
  wait_for(cond_fn, timeout_s, poll_s)
"""
from __future__ import annotations
import os
import json
import socket
import struct
import time

import pytest

try:
    import can
    CAN_AVAILABLE = True
except ImportError:
    can = None
    CAN_AVAILABLE = False

VCAN_IFACE   = os.getenv("VCAN_IFACE", "vcan0")
QMP_SOCK     = os.getenv("QMP_SOCK", "/tmp/cc_ic_qmp.sock")   # Unix socket path
QMP_HOST     = os.getenv("QMP_HOST", "")                       # set for TCP fallback
QMP_PORT     = int(os.getenv("QMP_PORT", "4444"))
FB_BASE      = 0x47100000   # IC vECU framebuffer base (1920×720 XRGB8888)
FB_SIZE      = 1920 * 720 * 4
FB_BASE_RGB  = 0x05000000   # older RGB565 vECU
FB_SIZE_RGB  = 1920 * 720 * 2

_DBC_PATH = os.path.join(os.path.dirname(__file__),
                          "../../02_network_db/cruise_control.dbc")


# ─── CAN bus ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def canbus():
    if not CAN_AVAILABLE:
        pytest.skip("python-can not installed")
    try:
        bus = can.interface.Bus(VCAN_IFACE, interface="socketcan")
    except Exception as exc:
        pytest.skip(f"vcan0 not available: {exc}")
    yield bus
    bus.shutdown()


def send_can(bus, arb_id: int, data: list) -> None:
    msg = can.Message(arbitration_id=arb_id, data=bytes(data), is_extended_id=False)
    bus.send(msg)


# ─── DBC ─────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def dbc():
    try:
        import cantools
    except ImportError:
        pytest.skip("cantools not installed")
    try:
        return cantools.database.load_file(_DBC_PATH)
    except Exception as exc:
        pytest.skip(f"Could not load DBC: {exc}")


def can_recv_signal(bus, db, msg_name: str, signal_name: str,
                    timeout: float = 0.5):
    """Listen on vcan0 for msg_name frame; decode and return signal_name value."""
    deadline = time.monotonic() + timeout
    try:
        msg_def = db.get_message_by_name(msg_name)
    except KeyError:
        return None
    while time.monotonic() < deadline:
        remaining = max(0.001, deadline - time.monotonic())
        frame = bus.recv(timeout=remaining)
        if frame and frame.arbitration_id == msg_def.frame_id:
            try:
                decoded = db.decode_message(frame.arbitration_id, bytes(frame.data))
                return decoded.get(signal_name)
            except Exception:
                pass
    return None


# ─── SOME/IP multicast ───────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def someip_sub():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", 30490))
        mreq = struct.pack("4sL", socket.inet_aton("239.0.0.1"), socket.INADDR_ANY)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        s.settimeout(1.0)
    except Exception as exc:
        pytest.skip(f"SOME/IP multicast not available: {exc}")
    yield s
    s.close()


def someip_recv(sock, service_id: int, timeout: float = 1.0) -> bytes | None:
    """Read SOME/IP UDP packets; return first PDU whose service_id (bytes 0-1) matches."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data, _ = sock.recvfrom(4096)
            if len(data) >= 8 and struct.unpack(">H", data[0:2])[0] == service_id:
                return data
        except socket.timeout:
            pass
    return None


# ─── QMP / framebuffer ───────────────────────────────────────────────────────

def _qmp_connect():
    """Connect to QEMU QMP. Tries Unix socket first, then TCP."""
    if QMP_SOCK and os.path.exists(QMP_SOCK):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(2.0)
        s.connect(QMP_SOCK)
    elif QMP_HOST:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2.0)
        s.connect((QMP_HOST, QMP_PORT))
    else:
        raise ConnectionRefusedError("QMP socket not found and QMP_HOST not set")
    _recv = lambda: json.loads(s.recv(4096).decode())
    _recv()   # greeting
    s.sendall(json.dumps({"execute": "qmp_capabilities"}).encode())
    _recv()   # OK
    return s


@pytest.fixture(scope="session")
def qmp():
    try:
        s = _qmp_connect()
    except Exception as exc:
        pytest.skip(f"QEMU QMP not reachable: {exc}")
    yield s
    s.close()


def qmp_read_fb(s, tmpfile: str = "/tmp/ic_fb_test.bin",
                base: int = FB_BASE, size: int = FB_SIZE) -> bytes:
    """QMP memsave → read raw framebuffer bytes."""
    cmd = json.dumps({"execute": "memsave",
                      "arguments": {"val": base, "size": size,
                                    "filename": tmpfile}})
    s.sendall(cmd.encode())
    s.recv(4096)
    with open(tmpfile, "rb") as f:
        return f.read()


def fb_region(data: bytes, x: int, y: int, w: int, h: int,
              stride_px: int = 1920, bpp: int = 4) -> bytes:
    """Extract rectangle from XRGB8888 framebuffer (default 1920 px wide, 4 B/px)."""
    stride = stride_px * bpp
    out = bytearray()
    for row in range(h):
        offset = (y + row) * stride + x * bpp
        out += data[offset: offset + w * bpp]
    return bytes(out)


def fb_hash(data: bytes) -> int:
    return hash(data)


def zone_pixels(data: bytes, zone: int) -> bytes:
    """Return 80×80 px XRGB8888 region for telltale zone 1–7 (y=40, 150 px spacing)."""
    zone_x = {1: 400, 2: 550, 3: 700, 4: 850, 5: 1000, 6: 1150, 7: 1300}
    x = zone_x.get(zone, 400)
    return fb_region(data, x, 40, 80, 80)


# ─── Timing helper ───────────────────────────────────────────────────────────

def wait_for(cond_fn, timeout_s: float = 1.0, poll_s: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if cond_fn():
            return True
        time.sleep(poll_s)
    return False
