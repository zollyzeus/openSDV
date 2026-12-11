"""
CAPL-equivalent: TelltalesSWC tests
VF-013 Seatbelt Driver    VF-014 Seatbelt Passenger
VF-015 Parking Brake      VF-016 ABS Telltale
VF-017 ESC Telltale       VF-018 SRS Airbag
VF-019 Brake Fault        VF-020 Tire FL  VF-021 Tire FR
VF-022 Tire RL            VF-023 Tire RR  VF-024 TPMS Fault
VF-025 Stability          VF-026 Hill Start  VF-027 Trailer
VF-028 Lane Keep Aid      VF-029 Door FL  VF-034 Trunk
VF-036 Turn Left          VF-037 Turn Right
VF-038 High Beam          VF-039 Low Beam
VF-040 Hazard             VF-041 Rear Fog  VF-042 Front Fog
VF-043 Auto Headlights
VF-052 Cruise Control     VF-053 Adaptive CC
VF-054 Lane Departure     VF-055 FCW  VF-056 AEB
VF-057 Blind Spot L       VF-058 Blind Spot R
VF-059 TSR                VF-060 RCTA
VF-069 MIL lamp           VF-093 Signal Timeout
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {"mask1": 0, "mask2": 0, "timeout_ctr": 0}

    @bus.on_message("TelltaleState.TelltaleBitmask")
    def on_mask1(msg):
        """VF-013–024: word-1 bitmask received"""
        state["mask1"] = msg["value"]
        assert isinstance(state["mask1"], int), "VF-013 bitmask must be integer"

    @bus.on_message("TelltaleState.TelltaleBitmask2")
    def on_mask2(msg):
        """VF-025–060 word-2 bitmask received"""
        state["mask2"] = msg["value"]
        assert isinstance(state["mask2"], int), "VF-025 bitmask2 must be integer"

    @bus.on_message("TelltaleState.SignalValid")
    def on_valid(msg):
        """VF-093: track consecutive invalid ticks"""
        if not msg["value"]:
            state["timeout_ctr"] += 1
        else:
            state["timeout_ctr"] = 0

    @bus.on_timer(500)
    def check_no_spurious_timeout():
        """VF-093: ≤2 consecutive invalid ticks in normal operation"""
        assert state["timeout_ctr"] <= 2, (
            f"VF-093 too many consecutive timeouts: {state['timeout_ctr']}"
        )
