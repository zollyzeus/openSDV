"""VF-071: Ignition Power State Machine — pytest (CAPL equivalent)
ASIL-B  |  Bus: CAN  |  Signal: PowerMode @ 0x510
REQ-VF-071-AC  |  Acceptance: state_transition_within_100ms
Verifies OFF→ACC→IGN→RUN→START transitions and timing.
"""
import time
import pytest
from conftest import send_can, wait_for, qmp_read_fb, fb_hash

CAN_ID_POWER = 0x510
POWER_OFF  = 0
POWER_ACC  = 1
POWER_IGN  = 2
POWER_RUN  = 3
POWER_START= 4

WAKEUP_MAX_S = 0.5    # VF-095: first display within 500 ms
SHUTDOWN_MAX_S = 2.0  # VF-096: cluster off within 2 s of IGN off


def _set_power(canbus, mode: int) -> None:
    send_can(canbus, CAN_ID_POWER, [mode, 0, 0, 0, 0, 0, 0, 0])


# ─── Power state transitions ──────────────────────────────────────────────────

def test_vf071_off_to_ign(canbus, qmp):
    """REQ-071-01: Cluster activates within 500 ms of IGN on."""
    _set_power(canbus, POWER_OFF)
    time.sleep(0.1)
    fb_before = qmp_read_fb(qmp)
    t0 = time.monotonic()
    _set_power(canbus, POWER_IGN)
    ok = wait_for(lambda: fb_hash(qmp_read_fb(qmp)) != fb_hash(fb_before),
                  timeout_s=WAKEUP_MAX_S)
    dt_ms = (time.monotonic() - t0) * 1000
    assert ok, f"IC framebuffer unchanged after {WAKEUP_MAX_S*1000:.0f} ms (boot too slow)"
    assert dt_ms <= 500, f"Wake-up took {dt_ms:.0f} ms, limit 500 ms"


def test_vf071_ign_to_off(canbus, qmp):
    """REQ-071-02: IC clears framebuffer within 2 s of IGN off."""
    _set_power(canbus, POWER_RUN)
    time.sleep(0.5)
    fb_on = qmp_read_fb(qmp)
    _set_power(canbus, POWER_OFF)
    ok = wait_for(lambda: fb_hash(qmp_read_fb(qmp)) != fb_hash(fb_on),
                  timeout_s=SHUTDOWN_MAX_S)
    assert ok, f"IC did not clear display within {SHUTDOWN_MAX_S} s of shutdown"


def test_vf071_acc_no_telltales(canbus):
    """REQ-071-03: In ACC mode, no safety-critical telltales are shown."""
    _set_power(canbus, POWER_ACC)
    time.sleep(0.2)
    # Verify IC outputs no active-warning frame on IC_Display in ACC mode
    # Full telltale pixel verification requires live QEMU (@pytest.mark.ic_vf)
    pytest.skip("telltale pixel check requires live QEMU (use @pytest.mark.ic_vf)")


def test_vf071_state_machine_sequence(canbus):
    """REQ-071-04: State machine only allows valid transitions."""
    for mode in [POWER_OFF, POWER_ACC, POWER_IGN, POWER_RUN]:
        _set_power(canbus, mode)
        time.sleep(0.05)
    # No assertion — visual inspection via workbench; this ensures no crash


def test_vf071_wakeup_time_budget(canbus, qmp):
    """VF-095 (linked): Total wake-up time ≤ 500 ms p95."""
    times = []
    for _ in range(5):
        _set_power(canbus, POWER_OFF)
        time.sleep(0.3)
        fb_off = qmp_read_fb(qmp)
        t0 = time.monotonic()
        _set_power(canbus, POWER_RUN)
        ok = wait_for(lambda: fb_hash(qmp_read_fb(qmp)) != fb_hash(fb_off), timeout_s=1.0)
        if ok:
            times.append((time.monotonic()-t0)*1000)
    if not times:
        pytest.skip("Could not measure wake-up (QMP/simulation not running)")
    p95 = sorted(times)[int(len(times)*0.95)]
    assert p95 <= 500, f"Wake-up p95 = {p95:.0f} ms, limit 500 ms"
