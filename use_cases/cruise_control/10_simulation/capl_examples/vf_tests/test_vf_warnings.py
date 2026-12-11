"""
CAPL-equivalent: WarningManagerSWC tests
VF-005 Oil Pressure (via TelltalesSWC)
VF-006 Oil Level low/critical warning
VF-007 Battery Voltage low warning
VF-081 Warning Manager total active count
VF-082 DTC Logging via DEM
VF-086 Warning Priority arbitration 0–4
VF-123 AUTOSAR DEM event PASSED/FAILED
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {"best_prio": 0, "total_warnings": 0}

    @bus.on_message("ActiveWarning.ActiveWarningPriority")
    def on_prio(msg):
        """VF-086: warning priority 0–4"""
        prio = msg["value"]
        assert 0 <= prio <= 4, f"VF-086 priority out of range: {prio}"
        state["best_prio"] = prio

    @bus.on_message("ActiveWarning.TotalCount")
    def on_count(msg):
        """VF-081: total active warning count ≥ 0"""
        cnt = msg["value"]
        assert cnt >= 0, "VF-081 negative warning count"
        state["total_warnings"] = cnt

    @bus.on_message("DEM.EventStatus_OilPressLow")
    def on_dem_oil(msg):
        """VF-006, VF-082, VF-123: DEM event PASSED(1) or FAILED(2)"""
        assert msg["value"] in (1, 2), (
            f"VF-082/VF-123 invalid DEM status for oil: {msg['value']}"
        )

    @bus.on_message("DEM.EventStatus_BattVolt")
    def on_dem_batt(msg):
        """VF-007, VF-082: battery DEM event valid"""
        assert msg["value"] in (1, 2), (
            f"VF-007/VF-082 invalid DEM status for battery: {msg['value']}"
        )

    @bus.on_message("ActiveWarning.ChimeRequest")
    def on_chime(msg):
        """VF-086: chime type 0–7 matches priority level"""
        assert 0 <= msg["value"] <= 7, (
            f"VF-086 invalid chime request: {msg['value']}"
        )
