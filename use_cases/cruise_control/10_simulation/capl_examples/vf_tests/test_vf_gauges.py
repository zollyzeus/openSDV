"""
CAPL-equivalent: GaugeSWC tests
VF-002 Tachometer 0–8000 RPM with needle smoothing
VF-003 Fuel Gauge 0–100% with low-fuel warning <10%
VF-004 Coolant Temp -40 to 130°C with overheat warning >115°C
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {"rpm": 0, "fuel_pct": 0, "coolant_c": 0}

    @bus.on_message("GaugeDisplay.RPM")
    def on_rpm(msg):
        """VF-002: RPM must be 0–8000"""
        rpm = msg["value"]
        assert 0 <= rpm <= 8000, f"VF-002 RPM out of range: {rpm}"
        state["rpm"] = rpm

    @bus.on_message("GaugeDisplay.FuelPct")
    def on_fuel(msg):
        """VF-003: fuel 0–100%; low warning triggered below 10%"""
        f = msg["value"]
        assert 0 <= f <= 100, f"VF-003 fuel pct out of range: {f}"
        state["fuel_pct"] = f

    @bus.on_message("GaugeDisplay.CoolantC")
    def on_coolant(msg):
        """VF-004: coolant -40 to 130°C"""
        t = msg["value"]
        assert -40 <= t <= 130, f"VF-004 coolant temp out of range: {t}"
        state["coolant_c"] = t

    @bus.on_message("GaugeDisplay.CoolantWarning")
    def on_coolant_warn(msg):
        """VF-004: overheat warning only when coolant ≥ 115°C"""
        if msg["value"]:
            assert state["coolant_c"] >= 115, (
                f"VF-004 overheat warning raised at {state['coolant_c']}°C < 115°C"
            )
