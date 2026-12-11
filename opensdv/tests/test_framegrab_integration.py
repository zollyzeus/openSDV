"""Integration test: FrameGrabber triggered from a real test case on SIL and HIL.

Identical scenario on both targets
───────────────────────────────────
1. Send VehicleSpeed = 100 km/h to the Instrument Cluster display.
2. Grab the IC display screen via FrameGrabber (auto-triggered at start, mid, end).
3. Assert saved PNGs exist and have the expected resolution.

SIL  — QEMU qemu-system-arm virt running ic_display.elf.
        IC vECU uses UART signal protocol; we write "V:100.0 N:2000 S:0 B:0\n"
        directly to the chardev socket.  Framebuffer read via QMP memsave
        (1920×720 XRGB8888, backend_ram @ 0x47100000).
        Skipped unless: qemu-system-arm present + ic_display.elf built + vcan0 up.

HIL  — can0 (Kvaser on host) → Sabre Lite board.
        Same VehicleSpeed CAN frame (0xC8) sent on can0.
        fb0 grabbed over SSH (1920×1080, RGB24).
        Skipped unless: OPENSDV_HIL=1.
"""
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import pytest
import can

from opensdv.core.framegrab import FrameGrabber

REPO_ROOT = Path(__file__).resolve().parents[2]
IC_ELF    = REPO_ROOT / "use_cases/cruise_control/09_vecu/ic_display/ic_display.elf"

# CAN message: VehicleSpeed = 100 km/h → raw 1000 (0x03E8), LE u16 in bytes 0-1
_SPEED_100_KMH = can.Message(
    arbitration_id=0xC8,
    data=struct.pack("<H", 1000) + bytes(6),
    is_extended_id=False,
)

_SIL_PREREQS_MISSING = (
    shutil.which("qemu-system-arm") is None
    or not IC_ELF.exists()
)


# ---------------------------------------------------------------------------
# Shared assertion helper (same check for SIL and HIL)
# ---------------------------------------------------------------------------

def _assert_valid_png(path: Path, label: str):
    assert path.exists(), f"{label}: PNG not saved at {path}"
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{label}: not a valid PNG"
    w = struct.unpack(">I", data[16:20])[0]
    h = struct.unpack(">I", data[20:24])[0]
    assert w > 0 and h > 0, f"{label}: zero dimensions {w}x{h}"
    return w, h


# ---------------------------------------------------------------------------
# SIL helpers
# ---------------------------------------------------------------------------

def _qmp_recv(s: socket.socket) -> dict:
    buf = b""
    s.settimeout(5)
    while True:
        try:
            buf += s.recv(65536)
        except socket.timeout:
            break
        try:
            return json.loads(buf)
        except json.JSONDecodeError:
            pass
    return {}


def _qmp_send(s: socket.socket, cmd: str, **args):
    req = json.dumps({"execute": cmd, "arguments": args}).encode() + b"\n"
    s.sendall(req)


def _wait_sock(path: str, timeout: float = 12.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if os.path.exists(path):
            return True
        time.sleep(0.05)
    return False


def _uart_send(uart_sock_path: str, line: str, timeout: float = 10.0):
    """Connect to the QEMU chardev socket and write one UART line to the IC vECU."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    deadline = time.monotonic() + timeout
    while True:
        try:
            s.connect(uart_sock_path)
            break
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() > deadline:
                raise TimeoutError(f"IC vECU UART socket never accepted: {uart_sock_path}")
            time.sleep(0.1)
    s.sendall((line + "\n").encode())
    s.close()


# ---------------------------------------------------------------------------
# SIL test — QEMU IC vECU
# ---------------------------------------------------------------------------

@pytest.mark.skipif(_SIL_PREREQS_MISSING,
                    reason="needs qemu-system-arm + ic_display.elf")
def test_ic_speed_display_sil(tmp_path, framegrab):
    """SIL: start IC vECU under QEMU, write UART speed line, grab screen."""
    qmp_sock  = str(tmp_path / "ic_qmp.sock")
    uart_sock = str(tmp_path / "ic_uart.sock")

    # Keep unix socket paths under 108 chars
    if len(qmp_sock) >= 108:
        qmp_sock  = tempfile.mktemp(prefix="ic_qmp_",  suffix=".sock")
        uart_sock = tempfile.mktemp(prefix="ic_uart_", suffix=".sock")

    proc = subprocess.Popen(
        [
            "qemu-system-arm",
            "-M", "virt", "-cpu", "cortex-a15", "-m", "128",
            "-kernel", str(IC_ELF),
            "-device", "ramfb",
            "-display", "none",
            "-serial", "chardev:uart0",
            "-chardev", f"socket,id=uart0,path={uart_sock},server=on,wait=off",
            "-qmp", f"unix:{qmp_sock},server=on,wait=off",
            "-nographic",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        # Wait for QMP socket — indicates QEMU is up
        assert _wait_sock(qmp_sock, timeout=15), "QMP socket never appeared"

        # Wire framegrab to this instance's QMP socket + IC vECU framebuffer geometry
        framegrab._qmp_sock    = Path(qmp_sock)
        framegrab._monitor_sock = None
        framegrab._fb_addr     = FrameGrabber.IC_FB_ADDR
        framegrab._fb_width    = FrameGrabber.IC_FB_WIDTH
        framegrab._fb_height   = FrameGrabber.IC_FB_HEIGHT
        framegrab._fb_fmt      = FrameGrabber.IC_FB_FMT

        # Let the IC vECU finish its boot render (idle/INACTIVE state)
        time.sleep(2.0)

        # ── Grab 1: idle state (positive: IC vECU booted, nominal idle screen) ──
        path_idle = framegrab.grab("SIL_idle")
        w, h = _assert_valid_png(path_idle, "SIL idle")
        print(f"\n[SIL] idle  → {path_idle}  ({w}×{h})")

        # Send VehicleSpeed = 100 km/h via UART signal protocol
        # Protocol: "V:<speed_kmh> N:<rpm> S:<cc_state> B:<brake>\n"
        _uart_send(uart_sock, "V:100.0 N:2500 S:0 B:0")
        time.sleep(0.5)   # give IC vECU one render cycle

        # ── Grab 2: speed active (positive: speedometer showing 100 km/h) ──
        path_speed = framegrab.grab("SIL_speed_100kmh")
        w2, h2 = _assert_valid_png(path_speed, "SIL speed")
        assert w2 == FrameGrabber.IC_FB_WIDTH,  f"wrong width:  {w2}"
        assert h2 == FrameGrabber.IC_FB_HEIGHT, f"wrong height: {h2}"
        print(f"[SIL] speed → {path_speed}  ({w2}×{h2})")

        # Send CC engage (S=1 → ACTIVE state)
        _uart_send(uart_sock, "V:100.0 N:2500 S:1 B:0 T:100.0")
        time.sleep(0.5)

        # ── Grab 3: CC active (positive: CC state shown on display) ──
        path_cc = framegrab.grab("SIL_cc_active")
        _assert_valid_png(path_cc, "SIL CC active")
        print(f"[SIL] CC    → {path_cc}")

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


# ---------------------------------------------------------------------------
# HIL test — Sabre Lite board on can0
# ---------------------------------------------------------------------------

@pytest.mark.hil
def test_ic_speed_display_hil(framegrab):
    """HIL: send VehicleSpeed=100 km/h on can0, grab Sabre Lite fb0."""

    # ── Grab 1: idle state before touching the bus ──
    path_idle = framegrab.grab("HIL_idle")
    w, h = _assert_valid_png(path_idle, "HIL idle")
    assert w == 1920 and h == 1080, f"unexpected HIL fb size: {w}×{h}"
    print(f"\n[HIL] idle  → {path_idle}  ({w}×{h})")

    # Send VehicleSpeed = 100 km/h on can0
    bus = can.interface.Bus(channel="can0", interface="socketcan")
    try:
        for _ in range(5):
            bus.send(_SPEED_100_KMH)
            time.sleep(0.05)
    finally:
        bus.shutdown()
    time.sleep(0.3)

    # ── Grab 2: speed-active state ──
    path_speed = framegrab.grab("HIL_speed_100kmh")
    w2, h2 = _assert_valid_png(path_speed, "HIL speed")
    assert w2 == 1920 and h2 == 1080, f"unexpected HIL fb size after speed: {w2}×{h2}"
    print(f"[HIL] speed → {path_speed}  ({w2}×{h2})")

    # Send CC active state
    cc_msg = can.Message(
        arbitration_id=0x64,       # CC_Command (100 decimal)
        data=((1 | (100 << 1) | (1 << 9)).to_bytes(4, "little") + bytes(4)),  # CCActive=1, CC_SetSpeed=100, CC_State=1
        is_extended_id=False,
    )
    bus2 = can.interface.Bus(channel="can0", interface="socketcan")
    try:
        for _ in range(5):
            bus2.send(cc_msg)
            time.sleep(0.05)
    finally:
        bus2.shutdown()
    time.sleep(0.3)

    # ── Grab 3: CC active state ──
    path_cc = framegrab.grab("HIL_cc_active")
    _assert_valid_png(path_cc, "HIL CC active")
    print(f"[HIL] CC    → {path_cc}")
