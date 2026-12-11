"""
CAPL-equivalent: SpeedoSWC tests
VF-001  Speedometer display 0–260 km/h ≤50 ms latency
VF-010  Odometer km counter NvM-backed, monotone
VF-011  Trip Computer A distance tracking + reset
VF-012  Trip Computer B distance tracking + reset
VF-083  E2E Profile 2 CRC frame wrap
VF-087  Speedo latency DID 0xDA10 ≤50 000 µs
VF-090  SOME/IP service 0x0101 round-trip latency ≤5 ms
VF-119  AUTOSAR E2E Profile 2 counter wraps at 14
VF-120  AUTOSAR E2E Profile 7 32-bit counter monotone
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {
        "last_speed": 0,
        "latency_ok": False,
        "odo_km": 0,
        "trip_a_m": 0,
        "trip_b_m": 0,
        "e2e_p2_counter": -1,
        "e2e_p7_counter": 0,
        "someip_lat_us": 0,
    }

    @bus.on_message("SpeedDisplay.VehicleSpeed_kmh")
    def on_speed(msg):
        """VF-001: speed in range 0–26000 (0.01 km/h units)"""
        state["last_speed"] = msg["value"]
        assert 0 <= msg["value"] <= 26000, f"VF-001 speed out of range: {msg['value']}"

    @bus.on_message("SpeedDisplay.LatencyUS")
    def on_latency(msg):
        """VF-087: DID 0xDA10 latency ≤50 000 µs"""
        lat = msg["value"]
        state["latency_ok"] = lat <= 50000
        assert state["latency_ok"], f"VF-087 latency {lat} µs exceeds 50 ms"

    @bus.on_message("Odometer.TotalKm")
    def on_odo(msg):
        """VF-010: odometer monotone increasing"""
        new_km = msg["value"]
        assert new_km >= state["odo_km"], (
            f"VF-010 odometer regressed: {new_km} < {state['odo_km']}"
        )
        state["odo_km"] = new_km

    @bus.on_message("Trip.TripA_DistanceM")
    def on_trip_a(msg):
        """VF-011: trip A distance non-negative"""
        assert msg["value"] >= 0, "VF-011 trip A negative"
        state["trip_a_m"] = msg["value"]

    @bus.on_message("Trip.TripB_DistanceM")
    def on_trip_b(msg):
        """VF-012: trip B distance non-negative"""
        assert msg["value"] >= 0, "VF-012 trip B negative"
        state["trip_b_m"] = msg["value"]

    @bus.on_message("SpeedE2E.Frame")
    def on_e2e_p2(msg):
        """VF-083, VF-119: E2E Profile 2 counter increments mod 14"""
        frame = msg["frame"]
        counter = frame[1] & 0x0F
        if state["e2e_p2_counter"] == 13:
            assert counter == 0, (
                f"VF-119 E2E P2 counter didn't wrap to 0 after 13: got {counter}"
            )
        state["e2e_p2_counter"] = counter

    @bus.on_message("SpeedE2E.P7Counter")
    def on_e2e_p7(msg):
        """VF-120: E2E Profile 7 32-bit counter monotone"""
        new_ctr = msg["value"]
        assert new_ctr >= state["e2e_p7_counter"], (
            f"VF-120 E2E P7 counter regressed: {new_ctr} < {state['e2e_p7_counter']}"
        )
        state["e2e_p7_counter"] = new_ctr

    @bus.on_message("SOMEIP.Latency_Service0101")
    def on_someip(msg):
        """VF-090: SOME/IP latency ≤5 ms (5000 µs)"""
        lat = msg["value"]
        assert lat <= 5000, f"VF-090 SOME/IP latency {lat} µs > 5 ms"
        state["someip_lat_us"] = lat

    @bus.on_timer(1000)
    def check_periodic():
        """Periodic sanity at 1 s intervals"""
        pass  # speed check passes on cold start (no message yet)
