"""
CAPL-equivalent: V2X_SWC tests
VF-116 eCall — emergency call trigger flag
VF-117 GLOSA — Green Light Optimal Speed Advisory 0–130 km/h
VF-118 Road Hazard IMA — Intersection Movement Assist bitmask
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {"ecall_active": False, "glosa_kmh": 0, "hazard_flags": 0}

    @bus.on_message("V2X.ECallActive")
    def on_ecall(msg):
        """VF-116: eCall active flag bool"""
        assert msg["value"] in (0, 1), f"VF-116 invalid eCall value: {msg['value']}"
        state["ecall_active"] = bool(msg["value"])

    @bus.on_message("V2X.GLOSA_SpeedKmh")
    def on_glosa(msg):
        """VF-117: GLOSA advisory speed 0–130 km/h"""
        assert 0 <= msg["value"] <= 130, (
            f"VF-117 GLOSA speed out of range: {msg['value']}"
        )
        state["glosa_kmh"] = msg["value"]

    @bus.on_message("V2X.HazardFlags")
    def on_hazard(msg):
        """VF-118: Road Hazard IMA bitmask (uint8)"""
        assert 0 <= msg["value"] <= 0xFF, (
            f"VF-118 hazard flags out of range: {msg['value']}"
        )
        state["hazard_flags"] = msg["value"]

    @bus.on_message("V2X.PositionValid")
    def on_pos(msg):
        """VF-116–118: V2X position fix required for all services"""
        # True when GNSS has a valid fix; services should only be active then
        assert msg["value"] in (0, 1), f"VF-116 invalid position valid: {msg['value']}"
