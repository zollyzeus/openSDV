"""Unit tests for CruiseControl SWC (Python model).

Tests verify: state transitions, PID activation, brake deactivation,
HMI commands, speed clamping, anti-windup, saturation warning.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '05_model'))
from cc_model import CanBus, CruiseControl, CcState, CcHmiCmd, CcWarn


def make_cc(speed_kmh=50.0):
    bus = CanBus(vehicle_speed=speed_kmh)
    return CruiseControl(bus), bus


# ── State machine ─────────────────────────────────────────────────────────────

class TestStateTransitions:
    def test_initial_state_is_inactive(self):
        cc, _ = make_cc()
        assert cc.state == CcState.INACTIVE

    def test_set_cmd_activates_when_speed_in_range(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET
        bus.hmi_set_speed = 60.0
        cc.run()
        assert cc.state == CcState.ACTIVE

    def test_set_cmd_ignored_below_min_speed(self):
        cc, bus = make_cc(speed_kmh=20.0)
        bus.hmi_command = CcHmiCmd.SET
        bus.hmi_set_speed = 20.0
        cc.run()
        assert cc.state == CcState.INACTIVE

    def test_set_cmd_ignored_above_max_speed(self):
        cc, bus = make_cc(speed_kmh=210.0)
        bus.hmi_command = CcHmiCmd.SET
        bus.hmi_set_speed = 210.0
        cc.run()
        assert cc.state == CcState.INACTIVE

    def test_brake_transitions_active_to_override(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        assert cc.state == CcState.ACTIVE
        bus.brake_pedal = 1
        cc.run()
        assert cc.state == CcState.OVERRIDE

    def test_low_speed_transitions_active_to_override(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        bus.vehicle_speed = 20.0  # below deactivation threshold
        cc.run()
        assert cc.state == CcState.OVERRIDE

    def test_cancel_from_active_gives_inactive(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        bus.hmi_command = CcHmiCmd.CANCEL
        cc.run()
        assert cc.state == CcState.INACTIVE

    def test_resume_from_override_restores_active(self):
        cc, bus = make_cc(speed_kmh=60.0)
        # Activate
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        # Brake to override
        bus.brake_pedal = 1; cc.run()
        bus.brake_pedal = 0
        assert cc.state == CcState.OVERRIDE
        # Resume
        bus.hmi_command = CcHmiCmd.RESUME
        cc.run()
        assert cc.state == CcState.ACTIVE


# ── PID control ───────────────────────────────────────────────────────────────

class TestPidControl:
    def test_pid_active_only_when_cc_active(self):
        cc, bus = make_cc(speed_kmh=60.0)
        cc.run()
        assert cc.pid_output == 0.0

    def test_positive_pid_output_when_below_setpoint(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 80.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        cc.run()
        assert cc.pid_output > 0.0, "expect positive output when below setpoint"

    def test_negative_pid_output_when_above_setpoint(self):
        cc, bus = make_cc(speed_kmh=90.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 80.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        cc.run()
        assert cc.pid_output < 0.0, "expect negative output when above setpoint"

    def test_integral_clamped_to_max(self):
        cc, bus = make_cc(speed_kmh=0.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 200.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        for _ in range(10000):
            cc.run()
        assert abs(cc.integral) <= 50.0

    def test_integral_reset_on_activation(self):
        cc, bus = make_cc(speed_kmh=60.0)
        cc.integral = 999.0  # pollute
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        assert cc.integral == 0.0


# ── HMI speed commands ────────────────────────────────────────────────────────

class TestHmiCommands:
    def test_accel_increases_set_speed_by_5(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        bus.hmi_command = CcHmiCmd.ACCEL; cc.run()
        assert cc.set_speed == 65.0

    def test_decel_decreases_set_speed_by_5(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        bus.hmi_command = CcHmiCmd.DECEL; cc.run()
        assert cc.set_speed == 55.0

    def test_set_uses_hmi_speed_when_provided(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 90.0; cc.run()
        assert cc.set_speed == 90.0

    def test_set_uses_current_speed_when_hmi_speed_zero(self):
        cc, bus = make_cc(speed_kmh=72.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 0.0; cc.run()
        assert cc.set_speed == 72.0

    def test_cc_active_flag_set_in_bus(self):
        cc, bus = make_cc(speed_kmh=60.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 60.0; cc.run()
        assert bus.cc_active == 1

    def test_cc_active_flag_cleared_when_inactive(self):
        cc, bus = make_cc(speed_kmh=60.0)
        cc.run()
        assert bus.cc_active == 0


# ── Saturation warning ────────────────────────────────────────────────────────

class TestSaturationWarning:
    def test_no_warning_in_normal_operation(self):
        cc, bus = make_cc(speed_kmh=78.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 80.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        for _ in range(50):
            cc.run()
        assert bus.cc_warning == CcWarn.NONE

    def test_saturation_warning_after_20_ticks_at_max(self):
        # Need speed >= 30 for CC to activate, then setpoint far above
        cc, bus = make_cc(speed_kmh=30.0)
        bus.hmi_command = CcHmiCmd.SET; bus.hmi_set_speed = 200.0; cc.run()
        bus.hmi_command = CcHmiCmd.NOP
        for _ in range(30):
            cc.run()
        assert bus.cc_warning == CcWarn.SATURATION
