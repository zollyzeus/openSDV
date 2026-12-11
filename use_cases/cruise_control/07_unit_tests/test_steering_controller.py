"""Unit tests for SteeringController SWC."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '05_model'))
from cc_model import CanBus, SteeringController


def make_sc(speed_kmh=0.0):
    bus = CanBus(vehicle_speed=speed_kmh)
    return SteeringController(bus), bus


class TestSteeringController:
    def test_initial_speed_seeded_from_vehicle_speed(self):
        sc, _ = make_sc(speed_kmh=72.0)
        assert abs(sc.speed_mps - 72.0 / 3.6) < 0.01

    def test_cc_active_accelerates_vehicle(self):
        sc, bus = make_sc(speed_kmh=0.0)
        bus.cc_active    = 1
        bus.cc_set_speed = 80.0
        for _ in range(500):
            sc.run()
        assert bus.actual_speed > 20.0, "vehicle should accelerate under CC"

    def test_brake_decelerates_vehicle(self):
        sc, bus = make_sc(speed_kmh=80.0)
        sc.speed_mps = 80.0 / 3.6
        bus.brake_pedal = 1
        for _ in range(300):   # 3 s of braking
            sc.run()
        assert bus.actual_speed < 60.0, "brake should reduce speed after 3 s"

    def test_speed_converges_to_setpoint(self):
        sc, bus = make_sc(speed_kmh=0.0)
        bus.cc_active    = 1
        bus.cc_set_speed = 60.0
        for _ in range(3000):
            sc.run()
        # SC has only proportional control; allow 15 km/h steady-state error
        assert abs(bus.actual_speed - 60.0) < 15.0, \
            f"speed should be near setpoint, got {bus.actual_speed:.1f}"

    def test_speed_never_negative(self):
        sc, bus = make_sc(speed_kmh=5.0)
        sc.speed_mps = 5.0 / 3.6
        bus.brake_pedal = 1
        for _ in range(1000):
            sc.run()
        assert bus.actual_speed >= 0.0

    def test_throttle_lag_smooths_input(self):
        sc, bus = make_sc(speed_kmh=60.0)
        sc.speed_mps = 60.0 / 3.6
        bus.cc_active    = 1
        bus.cc_set_speed = 80.0
        sc.run()
        # After one step, throttle should not jump to 100% immediately
        assert abs(sc.throttle) < 50.0, "throttle lag should prevent instant jump"
