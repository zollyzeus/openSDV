"""Integration tests for the full Cruise Control system.

Runs the Python model for N steps and verifies end-to-end behaviour:
- CC activates at the right time
- Speed converges to setpoint
- Brake causes OVERRIDE
- Cancel returns to INACTIVE
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '05_model'))
from cc_model import CanBus, CruiseControl, SteeringController, BodyControl, HeadUnit, CcState, CcWarn, run_simulation


class TestSystemScenario:
    """Full scenario: 0–20 s simulation driven by HeadUnit script."""

    def _run(self, steps):
        log = run_simulation(steps=steps)
        return log

    def test_cc_inactive_before_hmi_set(self):
        log = self._run(steps=490)   # just before tick 50 HU fires (tick*10ms=490ms, HU tick 49)
        states = [s.cc_state for s in log]
        assert all(s == CcState.INACTIVE for s in states), \
            "CC should stay inactive until HMI SET command"

    def test_cc_activates_at_t5s(self):
        log = self._run(steps=510)   # 10 ticks after HU tick 50
        # HU tick 50 = CC step 500 (each HU tick = 10 CC ticks)
        last = log[-1]
        assert last.cc_state == CcState.ACTIVE, f"Expected ACTIVE, got {last.cc_state}"

    def test_set_speed_is_80_after_set(self):
        log = self._run(steps=510)
        assert log[-1].set_speed == 80.0

    def test_speed_increases_after_cc_activation(self):
        log = self._run(steps=700)
        speeds = [s.actual_spd for s in log[500:700]]
        assert speeds[-1] > speeds[0], "speed should increase under CC"

    def test_accel_command_raises_setpoint_to_85(self):
        log = self._run(steps=1010)   # HU tick 100 fires ACCEL
        assert log[-1].set_speed == 85.0, f"expected 85, got {log[-1].set_speed}"

    def test_decel_command_lowers_setpoint_to_80(self):
        log = self._run(steps=1210)   # HU tick 120 fires DECEL
        assert log[-1].set_speed == 80.0, f"expected 80, got {log[-1].set_speed}"

    def test_brake_at_t15s_causes_override(self):
        # BCM brake_start_tick = 1500, each step = 10ms so t=15s = step 1500
        log = self._run(steps=1510)
        last = log[-1]
        assert last.brake == 1
        assert last.cc_state == CcState.OVERRIDE, f"expected OVERRIDE, got {last.cc_state}"

    def test_cancel_at_t18s_causes_inactive(self):
        log = self._run(steps=1810)   # HU tick 180 fires CANCEL
        last = log[-1]
        assert last.cc_state == CcState.INACTIVE, f"expected INACTIVE, got {last.cc_state}"

    def test_no_fault_state_in_nominal_scenario(self):
        log = self._run(steps=2000)
        faults = [s for s in log if s.cc_state == CcState.FAULT]
        assert len(faults) == 0, f"unexpected FAULT states: {faults[:3]}"

    def test_speed_approaching_setpoint_at_steady_state(self):
        # At t=14s (step 1400) CC has been active for 9 s — speed should be approaching 80
        log = self._run(steps=1400)
        snap = log[-1]
        if snap.cc_state == CcState.ACTIVE:
            # Speed should be moving toward setpoint; allow 20 km/h error at t=14s
            assert abs(snap.actual_spd - snap.set_speed) < 20.0, \
                f"speed error too large: actual={snap.actual_spd:.1f} set={snap.set_speed:.1f}"

    def test_no_saturation_warning_during_normal_approach(self):
        # At steady state (t~14s) the PID should not be saturating
        log = self._run(steps=1400)
        last50 = log[-50:]
        sat = [s for s in last50 if s.warn == CcWarn.SATURATION]
        assert len(sat) == 0, "unexpected saturation warning at steady state"
