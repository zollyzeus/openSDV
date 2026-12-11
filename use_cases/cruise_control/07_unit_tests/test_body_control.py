"""Unit tests for BodyControl SWC."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '05_model'))
from cc_model import CanBus, BodyControl


class TestBodyControl:
    def test_speed_ramps_from_zero(self):
        bus = CanBus()
        bcm = BodyControl(bus)
        for _ in range(100):
            bcm.run()
        assert bus.vehicle_speed > 5.0

    def test_speed_reaches_80_at_ramp_end(self):
        bus = CanBus()
        bcm = BodyControl(bus)
        for _ in range(800):
            bcm.run()
        assert abs(bus.vehicle_speed - 80.0) < 2.0

    def test_brake_asserted_at_tick_1500(self):
        bus = CanBus()
        bcm = BodyControl(bus)
        for _ in range(1500):
            bcm.run()
        assert bus.brake_pedal == 1

    def test_brake_released_at_tick_1600(self):
        bus = CanBus()
        bcm = BodyControl(bus)
        for _ in range(1600):
            bcm.run()
        assert bus.brake_pedal == 0

    def test_speed_does_not_go_negative(self):
        bus = CanBus()
        bcm = BodyControl(bus)
        for _ in range(2000):
            bcm.run()
        assert bus.vehicle_speed >= 0.0
