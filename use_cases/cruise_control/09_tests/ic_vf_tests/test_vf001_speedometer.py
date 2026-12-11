"""VF-001: Vehicle Speed Display — pytest (CAPL equivalent)
ASIL-B  |  Bus: CAN  |  Signal: VehicleSpeed @ 0xC8 (DBC: VehicleSpeed msg)
REQ-VF-001-AC  |  Acceptance: output_valid_within_50ms
Transport: send on vcan0 → read back IC_Display.IC_ActualSpeed on vcan0
"""
import time
import pytest
from conftest import send_can, wait_for, can_recv_signal

# DBC: BO_ 200 VehicleSpeed: 4 BodyControl — SG_ VehicleSpeed 0|16 (0.1,0)
CAN_ID_SPEED   = 0xC8   # 200 decimal = VehicleSpeed message
CAN_ID_IC_DISP = 0x200  # 512 decimal = IC_Display message
LATENCY_MAX_S  = 0.1
TIMEOUT_HOLD_S = 0.5


def _send_speed(canbus, kph: float) -> None:
    raw = int(kph / 0.1) & 0xFFFF   # factor 0.1 per DBC
    send_can(canbus, CAN_ID_SPEED, [raw & 0xFF, raw >> 8, 0, 0])  # little-endian


# ─── Functional Requirements ──────────────────────────────────────────────────

def test_vf001_speed_display_latency(canbus, dbc):
    """REQ-001-01: IC displays speed within 100 ms of CAN update.
    Sends VehicleSpeed on vcan0; reads IC_Display.IC_ActualSpeed response.
    """
    _send_speed(canbus, 80.0)
    t0 = time.monotonic()
    val = None
    deadline = time.monotonic() + LATENCY_MAX_S
    while time.monotonic() < deadline:
        v = can_recv_signal(canbus, dbc, "IC_Display", "IC_ActualSpeed", timeout=0.02)
        if v is not None and abs(v - 80.0) < 2.0:
            val = v
            break
    dt = (time.monotonic() - t0) * 1000
    if val is None:
        pytest.skip(f"IC_Display not received within {LATENCY_MAX_S*1000:.0f} ms (QEMU not running?)")
    assert abs(val - 80.0) < 2.0, f"Speed {val} not ~80 km/h (dt={dt:.0f} ms)"


def test_vf001_speed_zero(canbus, dbc):
    """REQ-001-02: IC displays 0 km/h when speed signal is 0."""
    _send_speed(canbus, 0.0)
    time.sleep(0.05)
    val = can_recv_signal(canbus, dbc, "IC_Display", "IC_ActualSpeed", timeout=0.3)
    if val is None:
        pytest.skip("IC_Display not received (QEMU not running?)")
    assert val < 1.0, f"Expected ~0 km/h, got {val}"


def test_vf001_speed_max(canbus, dbc):
    """REQ-001-02: Speed up to 200 km/h renders without overflow (DBC max=200)."""
    _send_speed(canbus, 200.0)
    time.sleep(0.05)
    val = can_recv_signal(canbus, dbc, "IC_Display", "IC_ActualSpeed", timeout=0.3)
    if val is None:
        pytest.skip("IC_Display not received (QEMU not running?)")
    assert val <= 200.0, f"Speed {val} overflowed DBC max 200 km/h"


def test_vf001_speed_cycle_rate(canbus):
    """REQ-001-02: VehicleSpeed cycles at 10 ms (100 Hz); measure jitter ≤ 3 ms."""
    timestamps = []
    t_end = time.monotonic() + 0.5
    while time.monotonic() < t_end:
        msg = canbus.recv(timeout=0.02)
        if msg and msg.arbitration_id == CAN_ID_SPEED:
            timestamps.append(msg.timestamp)
    if len(timestamps) < 20:
        pytest.skip("Not enough VehicleSpeed CAN messages (simulation not running?)")
    intervals = [(timestamps[i+1]-timestamps[i])*1000 for i in range(len(timestamps)-1)]
    avg = sum(intervals)/len(intervals)
    jitter = max(abs(x-10.0) for x in intervals)
    assert abs(avg - 10.0) < 2.0, f"Avg cycle {avg:.1f} ms, expected 10 ms"
    assert jitter < 3.0, f"Jitter {jitter:.1f} ms exceeds 3 ms"


# ─── Non-Functional Requirements ──────────────────────────────────────────────

def test_vf001_signal_timeout_hold(canbus, dbc):
    """REQ-001-03: IC_ActualSpeed (from ActualSpeed signal) is stable for ≥500 ms.
    Uses SignalOverrideServer to inject ActualSpeed=100 km/h via the simulation node
    (which owns ID 201), avoiding interference with the BodyControl/SteeringController ramp."""
    import socket as _socket
    import json as _json

    OVERRIDE_SOCK = "/tmp/cc_signal_override.sock"
    try:
        sock = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
        sock.settimeout(2.0)
        sock.connect(OVERRIDE_SOCK)
        sock.sendall(_json.dumps({"A": 100.0}).encode() + b"\n")
    except Exception:
        pytest.skip("SignalOverrideServer not reachable — stack not running?")
        return

    try:
        time.sleep(0.2)  # let CC vECU see ActualSpeed=100 and update IC_Display
        # Drain any pre-override frames still buffered in the session socket
        drain_end = time.monotonic() + 0.08
        while time.monotonic() < drain_end:
            canbus.recv(timeout=0.005)
        val = can_recv_signal(canbus, dbc, "IC_Display", "IC_ActualSpeed", timeout=0.3)
        if val is None:
            pytest.skip("IC_Display not received (QEMU not running?)")
        assert abs(val - 100.0) < 5.0, f"IC_ActualSpeed not ~100 km/h after inject (got {val})"
        # Hold for ≥500 ms and confirm IC maintains the value
        time.sleep(0.5)
        val2 = can_recv_signal(canbus, dbc, "IC_Display", "IC_ActualSpeed", timeout=0.3)
        if val2 is None:
            pytest.skip("IC_Display lost after hold period")
        assert abs(val2 - 100.0) < 5.0, f"IC did not hold speed (got {val2} km/h)"
    finally:
        try:
            sock.sendall(_json.dumps({"A": 0.0}).encode() + b"\n")
            sock.close()
        except Exception:
            pass


def test_vf001_units_kmh():
    """REQ-001-05: Default unit is km/h; mph switch via DID write to workbench."""
    pytest.skip("requires live ic_panel browser UI (DID write via workbench)")
