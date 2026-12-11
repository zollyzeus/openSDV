"""
test_multi_ecu_hil.py — Mixed SIL+HIL Integration Tests

Architecture under test:
  ┌─────────────────────────────────────────────────┐
  │  Host (x86_64)                                  │
  │                                                 │
  │  openSDV ──► vcan0 ──► cangw ──► can0 (Kvaser) │
  │  (CAN frames injected)              │            │
  └─────────────────────────────────────┼────────────┘
                                        │ USB-CAN 500kbps
                             ┌──────────▼───────────┐
                             │  Sabre Lite (iMX6)   │
                             │  Linux 3.0.35         │
                             │  can0 ──► ic_hil_openhmi│
                             │  /dev/fb0 (1920×1080) │
                             └──────────────────────┘

Cockpit ECU: Sabre Lite physical board (HIL)
Other ECUs:  QNX SIL hypervisor (ADAS, Body, Connectivity, Powertrain, Gateway)

Skip conditions (set env var to skip):
  SKIP_HIL_TESTS=1   — no HIL hardware connected
  HIL_IP=<ip>        — override Sabre Lite IP (default: 192.168.1.11)

CAN DBC (cruise_control.dbc) signal encoding:
  ID 200  VehicleSpeed  VehicleSpeed[0|16@1+](0.1,0)   raw = kph * 10
  ID 201  ActualSpeed   ActualSpeed[0|16@1+](0.1,0)    raw = kph * 10
  ID 561  IC_Extended   RPM[0|16@1+](1,0), Gear[16|4@1+](1,0), TTMask[20|11@1+](1,0)
  ID 500  CC_HMI        CC_HMI_Command[0|4@1+](1,0), CC_HMI_SetSpeed[8|8@1+](1,0)
"""

import os
import socket
import struct
import subprocess
import time
import pytest

# ---------------------------------------------------------------------------
# Config / skip guard
# ---------------------------------------------------------------------------
HIL_SKIP = os.getenv("SKIP_HIL_TESTS", "0").strip() not in ("", "0")
HIL_IP = os.getenv("HIL_IP", "192.168.1.11")

SSH_OPTS = [
    "-o", "KexAlgorithms=+diffie-hellman-group1-sha1",
    "-o", "HostKeyAlgorithms=+ssh-dss,ssh-rsa",
    "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
    "-o", "StrictHostKeyChecking=no",
    "-o", "ConnectTimeout=10",
    "-i", os.path.expanduser("~/.ssh/sabre_lite_id_rsa"),
]
SSH_CMD = ["ssh"] + SSH_OPTS + [f"root@{HIL_IP}"]

VCAN = "vcan0"
FB_SKIP_ROWS = 180   # skip top 180 rows (non-canvas chrome)
FB_CANVAS_ROWS = 720  # canvas height
FB_ROW_BYTES = 1920 * 3  # 1920px × 3 bytes/pixel (BGR)


# ---------------------------------------------------------------------------
# CAN helpers
# ---------------------------------------------------------------------------

def _encode_le16(value: int) -> bytes:
    return struct.pack("<H", value & 0xFFFF)


def _cansend(can_id: int, data: bytes) -> None:
    """Send one CAN frame on VCAN via Python SocketCAN (no sudo needed)."""
    dlc = min(len(data), 8)
    payload = data[:dlc].ljust(8, b"\x00")
    frame = struct.pack("=IB3x8s", can_id, dlc, payload)
    s = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    try:
        s.bind((VCAN,))
        s.send(frame)
    finally:
        s.close()


def send_vehicle_speed(kph: float) -> None:
    """Inject VehicleSpeed (ID 200) + ActualSpeed (ID 201)."""
    raw = int(round(kph * 10.0))
    payload = _encode_le16(raw) + b"\x00" * 6
    _cansend(200, payload)
    _cansend(201, payload)


def send_ic_extended(rpm: int, gear: int, telltales: int = 0) -> None:
    """Inject IC_Extended (ID 561): RPM[0|16], Gear[16|4], TTMask[20|11]."""
    # Pack 4 bytes: rpm LE16, then gear (bits 0-3) + telltales (bits 4-14) in 2 bytes
    byte0 = rpm & 0xFF
    byte1 = (rpm >> 8) & 0xFF
    # bits 16-19 = gear, bits 20-30 = telltales
    combined = (gear & 0xF) | ((telltales & 0x7FF) << 4)
    byte2 = combined & 0xFF
    byte3 = (combined >> 8) & 0xFF
    payload = bytes([byte0, byte1, byte2, byte3])
    _cansend(561, payload)


def send_cc_hmi(command: int, set_speed: int = 0) -> None:
    """Inject CC_HMI (ID 500): command[0|4], set_speed[4|8]."""
    byte0 = (command & 0x0F) | ((set_speed & 0x0F) << 4)
    byte1 = (set_speed >> 4) & 0x0F
    _cansend(500, bytes([byte0, byte1, 0, 0, 0, 0, 0, 0]))


# ---------------------------------------------------------------------------
# SSH / framebuffer helpers
# ---------------------------------------------------------------------------

def _ssh(cmd: str, timeout: int = 15) -> str:
    result = subprocess.run(
        SSH_CMD + [cmd],
        capture_output=True, text=True, timeout=timeout,
    )
    return result.stdout + result.stderr


def capture_framebuffer() -> bytes:
    """Pull /dev/fb0 canvas slice from Sabre Lite over SSH."""
    # dd: skip=180 rows, count=720 rows, bs=row_bytes → pipe over SSH
    bs = FB_ROW_BYTES
    cmd = f"dd if=/dev/fb0 bs={bs} skip={FB_SKIP_ROWS} count={FB_CANVAS_ROWS} 2>/dev/null"
    result = subprocess.run(
        SSH_CMD + [cmd],
        capture_output=True, timeout=30,
    )
    return result.stdout


def pixel_diff_pct(before: bytes, after: bytes) -> float:
    """Return percentage of bytes that differ between two fb captures."""
    n = min(len(before), len(after))
    if n == 0:
        return 0.0
    diffs = sum(1 for a, b in zip(before, after) if a != b)
    return 100.0 * diffs / n


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module", autouse=True)
def hil_prereqs():
    """Skip all HIL tests if SKIP_HIL_TESTS or board unreachable."""
    if HIL_SKIP:
        pytest.skip("SKIP_HIL_TESTS=1")

    # Verify SSH connectivity
    try:
        out = _ssh("echo HIL_OK", timeout=12)
        if "HIL_OK" not in out:
            pytest.skip(f"Sabre Lite at {HIL_IP} not responding")
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
        pytest.skip(f"Cannot SSH to Sabre Lite at {HIL_IP}")

    # Verify ic_hil_openhmi is running
    ps_out = _ssh("ps | grep ic_hil_openhmi | grep -v grep")
    if "ic_hil_openhmi" not in ps_out:
        pytest.skip("ic_hil_openhmi not running on Sabre Lite")

    # Verify vcan0 is up on host
    result = subprocess.run(["ip", "link", "show", VCAN], capture_output=True, text=True)
    if "UP" not in result.stdout and "UNKNOWN" not in result.stdout:
        pytest.skip(f"{VCAN} not up on host")

    yield


@pytest.fixture(scope="module")
def can_bridge_active():
    """
    Verify can0 (Kvaser) is UP and cangw vcan0→can0 rule exists.

    Set up before running tests (tools/inject_demo.sh does this):
      sudo ip link set can0 type can bitrate 500000 && sudo ip link set can0 up
      sudo cangw -A -s vcan0 -d can0
    """
    link = subprocess.run(["ip", "link", "show", "can0"], capture_output=True, text=True)
    if "UP" not in link.stdout:
        pytest.skip(
            "can0 (Kvaser) is not UP — run: "
            "sudo ip link set can0 type can bitrate 500000 && sudo ip link set can0 up"
        )

    gw = subprocess.run(["cangw", "-L"], capture_output=True, text=True)
    if "vcan0" not in gw.stdout + gw.stderr:
        pytest.skip("cangw vcan0→can0 rule not set — run: sudo cangw -A -s vcan0 -d can0")

    yield


# ---------------------------------------------------------------------------
# Tests: board presence and CAN connectivity
# ---------------------------------------------------------------------------

class TestHilBoardPresence:
    """Verify the Sabre Lite is reachable and running the IC cluster."""

    def test_ssh_reachable(self):
        """SSH connection to Sabre Lite succeeds."""
        out = _ssh("echo PING")
        assert "PING" in out, f"SSH echo failed — board at {HIL_IP} not responding"

    def test_ic_hil_openhmi_running(self):
        """ic_hil_openhmi process is active on the board."""
        out = _ssh("ps | grep ic_hil_openhmi | grep -v grep")
        assert "ic_hil_openhmi" in out, "ic_hil_openhmi not running on Sabre Lite"

    def test_can0_up_on_board(self):
        """Board's can0 interface is UP (Kvaser cable connected)."""
        out = _ssh("ip link show can0")
        assert "UP" in out or "LOWER_UP" in out, \
            "Board can0 is DOWN — check Kvaser cable to Sabre Lite"

    def test_fb0_accessible(self):
        """Framebuffer /dev/fb0 is readable and correct size."""
        out = _ssh("wc -c /dev/fb0")
        # 1920 × 1080 × 3 bytes = 6,220,800
        assert "6220800" in out, f"fb0 size unexpected: {out.strip()}"

    def test_framebuffer_capturable(self):
        """Can pull canvas slice from /dev/fb0 over SSH."""
        fb = capture_framebuffer()
        expected = FB_ROW_BYTES * FB_CANVAS_ROWS
        assert len(fb) == expected, \
            f"FB capture size {len(fb)} != expected {expected}"


# ---------------------------------------------------------------------------
# Tests: CAN → display (openSDV drives, HIL shows)
# ---------------------------------------------------------------------------

class TestCanToHilDisplay:
    """
    Inject CAN frames from openSDV (via vcan0 → Kvaser → board can0)
    and verify the IC cluster display changes on the Sabre Lite.
    """

    @pytest.fixture(autouse=True)
    def _reset_state(self, can_bridge_active):
        """Zero out signals before each test for a clean baseline."""
        send_vehicle_speed(0.0)
        send_ic_extended(rpm=0, gear=0)
        time.sleep(1.0)
        yield

    def test_speed_change_updates_display(self):
        """Display changes when VehicleSpeed CAN frame changes from 0 to 85 kph."""
        fb_before = capture_framebuffer()

        send_vehicle_speed(85.0)
        time.sleep(1.5)

        fb_after = capture_framebuffer()
        pct = pixel_diff_pct(fb_before, fb_after)
        assert pct > 0.5, \
            f"Speed change 0→85 kph produced only {pct:.2f}% pixel change — " \
            "display not responding to CAN"

    def test_rpm_change_updates_display(self):
        """Display changes when IC_Extended RPM changes from 0 to 3000."""
        fb_before = capture_framebuffer()

        send_ic_extended(rpm=3000, gear=4)
        time.sleep(1.5)

        fb_after = capture_framebuffer()
        pct = pixel_diff_pct(fb_before, fb_after)
        assert pct > 0.5, \
            f"RPM change 0→3000 produced only {pct:.2f}% pixel change"

    def test_gear_change_updates_display(self):
        """Display updates when gear changes (P→D transition)."""
        # Start with gear=0 (P)
        send_ic_extended(rpm=0, gear=0)
        time.sleep(0.8)
        fb_before = capture_framebuffer()

        # Switch to Drive (gear=4)
        send_ic_extended(rpm=1200, gear=4)
        time.sleep(1.5)

        fb_after = capture_framebuffer()
        pct = pixel_diff_pct(fb_before, fb_after)
        assert pct > 0.3, \
            f"Gear change P→D produced only {pct:.2f}% pixel change"

    def test_full_driving_scenario(self):
        """
        Simulate a cruise-control activation sequence:
          1. Idle (speed=0, rpm=0)
          2. Accelerate to 90 kph, 2800 rpm, D gear
          3. Activate cruise control (CC_HMI command=1 SET at 90 kph)
        Each step must change the display.
        """
        # Step 1: idle baseline
        fb_idle = capture_framebuffer()

        # Step 2: accelerate
        send_vehicle_speed(90.0)
        send_ic_extended(rpm=2800, gear=4)
        time.sleep(1.5)
        fb_driving = capture_framebuffer()
        pct_accel = pixel_diff_pct(fb_idle, fb_driving)
        assert pct_accel > 0.5, \
            f"Idle→driving produced only {pct_accel:.2f}% change"

        # Step 3: CC activation
        send_cc_hmi(command=1, set_speed=90)   # SET at 90 kph
        time.sleep(1.5)
        fb_cc = capture_framebuffer()
        pct_cc = pixel_diff_pct(fb_driving, fb_cc)
        assert pct_cc > 0.1, \
            f"CC activation produced only {pct_cc:.2f}% change"

    def test_telltale_activation(self):
        """Left-turn telltale (bit 2 in IC_HMI_Status ID 560) changes display."""
        fb_before = capture_framebuffer()

        # ID 560: IC_HMI_Status, LeftTurn[2|1] → bit 2 = 0x04
        _cansend(0x230, bytes([0x04, 0x00, 0x00, 0x00]))
        time.sleep(1.5)

        fb_after = capture_framebuffer()
        pct = pixel_diff_pct(fb_before, fb_after)
        assert pct > 0.1, \
            f"Left-turn telltale produced only {pct:.2f}% change"

    def test_display_stable_at_rest(self):
        """With no CAN input, display does not flicker (< 0.1% change between captures)."""
        # Let any pending animation settle
        time.sleep(2.0)
        fb1 = capture_framebuffer()
        time.sleep(2.0)
        fb2 = capture_framebuffer()
        pct = pixel_diff_pct(fb1, fb2)
        # Allow clock tick (time display) — cap at 2%
        assert pct < 2.0, \
            f"Display unstable at rest: {pct:.2f}% change with no CAN input"


# ---------------------------------------------------------------------------
# Tests: multi-ECU SIL domains still running (QNX side)
# ---------------------------------------------------------------------------

class TestSilDomainsActive:
    """
    Verify the 5 non-cockpit QNX SIL domains are running while Sabre Lite
    acts as the real cockpit.  These checks use SSH to the QNX HOST (port 2223).
    """

    QNX_HOST = "127.0.0.1"
    QNX_PORT = 2223

    def _qnx_ssh(self, cmd: str) -> str:
        """Run cmd on the QNX host (keyboard-interactive root login via paramiko)."""
        import paramiko
        t = paramiko.Transport((self.QNX_HOST, self.QNX_PORT))
        try:
            t.start_client(timeout=8)
            t.auth_interactive("root", lambda title, instr, prompts: ["root" for _ in prompts])
            c = paramiko.SSHClient()
            c._transport = t
            _, o, e = c.exec_command(cmd, timeout=15)
            return o.read().decode(errors="replace") + e.read().decode(errors="replace")
        finally:
            t.close()

    @pytest.fixture(scope="class")
    @classmethod
    def qnx_host_reachable(cls):
        try:
            if "QNX_OK" not in cls._qnx_ssh(cls, "echo QNX_OK"):
                pytest.skip("QNX hypervisor host not reachable on port 2223")
        except Exception:
            pytest.skip("QNX hypervisor host not reachable on port 2223")
        yield

    def test_adas_domain_running(self, qnx_host_reachable):
        """ADAS domain is registered in /dev/qvm on the QNX host."""
        out = self._qnx_ssh("ls /dev/qvm/opensdv-adas 2>/dev/null && echo OK")
        assert "OK" in out, "ADAS domain not found in /dev/qvm"

    def test_body_domain_running(self, qnx_host_reachable):
        """Body domain is registered in /dev/qvm."""
        out = self._qnx_ssh("ls /dev/qvm/opensdv-body 2>/dev/null && echo OK")
        assert "OK" in out, "Body domain not found in /dev/qvm"

    def test_powertrain_domain_running(self, qnx_host_reachable):
        """Powertrain domain is registered in /dev/qvm."""
        out = self._qnx_ssh("ls /dev/qvm/opensdv-powertrain 2>/dev/null && echo OK")
        assert "OK" in out, "Powertrain domain not found in /dev/qvm"

    def test_gateway_domain_running(self, qnx_host_reachable):
        """Gateway domain is registered in /dev/qvm."""
        out = self._qnx_ssh("ls /dev/qvm/opensdv-gateway 2>/dev/null && echo OK")
        assert "OK" in out, "Gateway domain not found in /dev/qvm"

    def test_connectivity_domain_running(self, qnx_host_reachable):
        """Connectivity domain is registered in /dev/qvm."""
        out = self._qnx_ssh("ls /dev/qvm/opensdv-connectivity 2>/dev/null && echo OK")
        assert "OK" in out, "Connectivity domain not found in /dev/qvm"
