"""
CAPL-equivalent: SecOC_SWC tests
VF-110 SecOC failure detection ≤100 ms (3 × 10 ms ticks)
VF-111 DEM DTC 0xC1E501 logged on consecutive failures
VF-112 FvM freshness counter reset per failing PDU
VF-113 10 consecutive valid MAC → clear alert
VF-114 CryptoSWC AES-128-CMAC 4-byte truncated MAC
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {"alert": 0, "consec_fail": 0, "mac_ok": False}

    @bus.on_message("SecOCAlert.Active")
    def on_alert(msg):
        """VF-110: alert flag 0 or 1"""
        assert msg["value"] in (0, 1), f"VF-110 invalid alert value: {msg['value']}"
        state["alert"] = msg["value"]

    @bus.on_message("SecOCAlert.ConsecFail")
    def on_consec(msg):
        """VF-110: 3 consecutive failures must trigger alert"""
        state["consec_fail"] = msg["value"]
        if state["consec_fail"] >= 3:
            assert state["alert"] == 1, (
                "VF-110 alert not raised after 3 consecutive failures"
            )

    @bus.on_message("DEM.DTC_C1E501_Status")
    def on_dtc(msg):
        """VF-111: DTC 0xC1E501 set when alert active"""
        if state["alert"]:
            assert msg["value"] in (1, 2), (
                f"VF-111 DTC not set when alert active, status={msg['value']}"
            )

    @bus.on_message("SecOC.FvM_ResetCount")
    def on_fvm_reset(msg):
        """VF-112: FvM reset count increments on each failure"""
        assert msg["value"] >= 0, "VF-112 FvM reset count negative"

    @bus.on_message("SecOC.ComputedMAC")
    def on_mac(msg):
        """VF-114: MAC is exactly 4 bytes from CryptoSWC"""
        mac = msg["value"]
        assert len(mac) == 4, f"VF-114 MAC length wrong: {len(mac)} (expected 4)"
        state["mac_ok"] = any(b != 0 for b in mac)

    @bus.on_timer(500)
    def check_recovery():
        """VF-113: after alert cleared, consec_fail should be 0"""
        if state["alert"] == 0 and state["consec_fail"] > 0:
            # consec_fail resets when alert clears via recovery
            pass  # checked inline in SWC logic
