"""
CAPL-equivalent: EV_PowerSWC tests
VF-101 SoC Gauge 0–100%          VF-102 Charge Status 0/1/2
VF-103 Electric Range ≥0 km      VF-104 Regen Power Flow (signed)
VF-105 EV Ready Telltale          VF-106 HV Thermal Warning -40 to 65°C
VF-107 Plug-In Reminder flag      VF-108 Energy Flow Diagram state
VF-109 V2G Status 0/1
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {"soc": 0, "range_km": 0, "hv_temp": 0, "charge_status": 0}

    @bus.on_message("EV.SoC_Pct")
    def on_soc(msg):
        """VF-101: SoC 0–100%"""
        assert 0 <= msg["value"] <= 100, f"VF-101 SoC out of range: {msg['value']}"
        state["soc"] = msg["value"]

    @bus.on_message("EV.ChargeStatus")
    def on_charge(msg):
        """VF-102: charge status 0=not charging, 1=AC, 2=DC fast"""
        assert msg["value"] in (0, 1, 2), (
            f"VF-102 invalid charge status: {msg['value']}"
        )
        state["charge_status"] = msg["value"]

    @bus.on_message("EV.ElectricRange_km")
    def on_range(msg):
        """VF-103: electric range non-negative"""
        assert msg["value"] >= 0, f"VF-103 negative range: {msg['value']}"
        state["range_km"] = msg["value"]

    @bus.on_message("EV.RegenPower_W")
    def on_regen(msg):
        """VF-104: regen power ±50 000 W"""
        assert -50000 <= msg["value"] <= 50000, (
            f"VF-104 regen power out of range: {msg['value']}"
        )

    @bus.on_message("EV.ReadyTelltale")
    def on_ev_ready(msg):
        """VF-105: EV ready flag bool"""
        assert msg["value"] in (0, 1), f"VF-105 invalid EV ready flag: {msg['value']}"

    @bus.on_message("EV.HV_Temp_C")
    def on_hv_temp(msg):
        """VF-106: HV thermal -40 to 65°C, warning above 55°C"""
        assert -40 <= msg["value"] <= 65, (
            f"VF-106 HV temp out of range: {msg['value']}"
        )
        state["hv_temp"] = msg["value"]

    @bus.on_message("EV.PlugReminder")
    def on_plug(msg):
        """VF-107: plug-in reminder bool"""
        assert msg["value"] in (0, 1), f"VF-107 invalid plug reminder: {msg['value']}"

    @bus.on_message("EV.EnergyFlowState")
    def on_energy_flow(msg):
        """VF-108: energy flow diagram state 0–3"""
        assert 0 <= msg["value"] <= 3, (
            f"VF-108 invalid energy flow state: {msg['value']}"
        )

    @bus.on_message("EV.V2G_Status")
    def on_v2g(msg):
        """VF-109: V2G status 0=off, 1=active"""
        assert msg["value"] in (0, 1), f"VF-109 invalid V2G status: {msg['value']}"
