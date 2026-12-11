"""Unit tests for HeadUnit SWC."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '05_model'))
from cc_model import CanBus, HeadUnit, CcHmiCmd


class TestHeadUnit:
    def test_initial_command_is_nop(self):
        bus = CanBus()
        hu  = HeadUnit(bus)
        assert bus.hmi_command == CcHmiCmd.NOP

    def test_set_command_fires_at_tick_50(self):
        bus = CanBus()
        hu  = HeadUnit(bus)
        for _ in range(50):
            hu.run()
        assert bus.hmi_command == CcHmiCmd.SET
        assert bus.hmi_set_speed == 80.0

    def test_command_reverts_to_nop_next_tick(self):
        bus = CanBus()
        hu  = HeadUnit(bus)
        for _ in range(51):
            hu.run()
        assert bus.hmi_command == CcHmiCmd.NOP

    def test_accel_fires_at_tick_100(self):
        bus = CanBus()
        hu  = HeadUnit(bus)
        for _ in range(100):
            hu.run()
        assert bus.hmi_command == CcHmiCmd.ACCEL

    def test_cancel_fires_at_tick_180(self):
        bus = CanBus()
        hu  = HeadUnit(bus)
        for _ in range(180):
            hu.run()
        assert bus.hmi_command == CcHmiCmd.CANCEL
