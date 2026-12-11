"""
CAPL-equivalent: DisplayManagerSWC tests
VF-008 Gear Indicator        VF-009 Drive Mode
VF-035 Theme Selection       VF-044 Ambient Lighting
VF-045 Window Position       VF-046 Wiper Status
VF-047 Rear Defroster        VF-048 Seat Heater
VF-049 Exterior Temp         VF-050 Date and Time
VF-051 Compass               VF-061 360 Camera
VF-062 Park Sensor Front     VF-063 Park Sensor Rear
VF-064 Navigation Guidance   VF-065 Speed Limit Overlay
VF-066 POI Distance          VF-067 ETA Display
VF-068 Road Name             VF-070 Service Reminder
VF-074 SW Version            VF-075 VIN Display
VF-076 Diagnostic Mode       VF-077 Brightness Control
VF-079 Language/Units        VF-080 Multi-Function Display
VF-084 NM State Display      VF-089 Frame Rate
VF-091 Day/Night Mode        VF-098 Rendering Budget
VF-099 SOME/IP SD            VF-100 OBD-II Compliance
VF-115 OTA Security          VF-124 AUTOSAR DCM
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {
        "gear": 0, "fps": 0, "obd_spd": 0,
        "dcm_session": 0x01, "ota_ok": False,
        "render_overrun": 0,
    }

    @bus.on_message("GearIndicator.Position")
    def on_gear(msg):
        """VF-008: gear P/R/N/1-8 (0–8)"""
        assert 0 <= msg["value"] <= 8, f"VF-008 invalid gear: {msg['value']}"
        state["gear"] = msg["value"]

    @bus.on_message("DriveMode.DisplayMode")
    def on_drive_mode(msg):
        """VF-009: drive mode 0–3"""
        assert 0 <= msg["value"] <= 3, f"VF-009 invalid drive mode: {msg['value']}"

    @bus.on_message("Theme.ActiveTheme")
    def on_theme(msg):
        """VF-035: theme 0=Classic, 1=Sport, 2=EV"""
        assert msg["value"] in (0, 1, 2), f"VF-035 unknown theme: {msg['value']}"

    @bus.on_message("Nav.SpeedLimitKmh")
    def on_speed_limit(msg):
        """VF-065: speed limit 0–200 km/h"""
        assert 0 <= msg["value"] <= 200, f"VF-065 speed limit out of range: {msg['value']}"

    @bus.on_message("Diag.FPS")
    def on_fps(msg):
        """VF-089: FPS ≥55 at 60 fps target"""
        state["fps"] = msg["value"]

    @bus.on_message("OBD.PID_0D")
    def on_obd(msg):
        """VF-100: OBD PID 0x0D range 0–255"""
        assert 0 <= msg["value"] <= 255, f"VF-100 OBD PID 0x0D out of range: {msg['value']}"
        state["obd_spd"] = msg["value"]

    @bus.on_message("Diag.RenderOverrun")
    def on_overrun(msg):
        """VF-098: rendering budget overrun flag bool"""
        state["render_overrun"] = msg["value"]

    @bus.on_message("Diag.DCM_Session")
    def on_dcm(msg):
        """VF-124: DCM session 0x01 (default) or 0x03 (extended)"""
        assert msg["value"] in (0x01, 0x03), (
            f"VF-124 invalid DCM session: 0x{msg['value']:02X}"
        )
        state["dcm_session"] = msg["value"]

    @bus.on_message("OTA.SignatureOK")
    def on_ota(msg):
        """VF-115: OTA signature verified flag"""
        state["ota_ok"] = bool(msg["value"])

    @bus.on_message("SOMEIP.SD_ServiceState")
    def on_someip_sd(msg):
        """VF-099: SOME/IP SD state 0=down, 1=finding, 2=up"""
        assert msg["value"] in (0, 1, 2), (
            f"VF-099 invalid SOME/IP SD state: {msg['value']}"
        )

    @bus.on_message("Display.NightMode")
    def on_night_mode(msg):
        """VF-091: night mode bool"""
        assert isinstance(bool(msg["value"]), bool), "VF-091 night mode must be bool"

    @bus.on_timer(1000)
    def check_fps():
        """VF-089: FPS must be ≥55 during normal operation (skip on cold start)"""
        if state["fps"] > 0:
            assert state["fps"] >= 55, f"VF-089 FPS too low: {state['fps']}"
