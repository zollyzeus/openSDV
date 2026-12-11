#!/usr/bin/env python3
"""Step 1: Extend ic_vf_requirements.csv with 4 derived columns.

Input:  02_requirements/ic_vf_requirements.csv
Output: 02_requirements/ic_vf_requirements_extended.csv

Deterministic: sorted by VF_ID; same input → same output.
"""
import csv
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parent.parent
SRC  = ROOT / "02_requirements" / "ic_vf_requirements.csv"
DST  = ROOT / "02_requirements" / "ic_vf_requirements_extended.csv"


# ── Signal name derivation ────────────────────────────────────────────────────
# Maps Short_Name keywords → (CAN signal name, nominal value)
_SIGNAL_MAP = {
    "Speedometer":       ("VehicleSpeed",    "80.0"),
    "Tachometer":        ("EngineRPM",        "2000"),
    "Fuel Gauge":        ("FuelLevel",        "50"),
    "Coolant Temp":      ("CoolantTemp_C",    "85"),
    "Oil Pressure":      ("OilPressure_mbar", "200"),
    "Oil Level":         ("OilLevelStatus",   "1"),
    "Battery Voltage":   ("BattVoltage_V",    "12.6"),
    "Gear Indicator":    ("CurrentGear",      "3"),
    "Drive Mode":        ("DriveMode",        "1"),
    "Odometer":          ("OdometerKm",       "12345"),
    "Trip Computer":     ("TripDistKm",       "50"),
    "Seatbelt":          ("SeatbeltStatus",   "1"),
    "Parking Brake":     ("ParkingBrake",     "1"),
    "ABS Telltale":      ("ABSFault",         "1"),
    "ESC Telltale":      ("ESCActive",        "1"),
    "SRS Airbag":        ("SRSFault",         "1"),
    "Brake Fault":       ("BrakeFault",       "1"),
    "Tire Pressure":     ("TirePressure_kPa", "250"),
    "TPMS":              ("TPMSFault",        "1"),
    "Stability Control": ("StabilityActive",  "1"),
    "Hill Start":        ("HSAActive",        "1"),
    "Trailer Stability": ("TrailerSway",      "1"),
    "Lane Keep":         ("LKAActive",        "1"),
    "Door Open":         ("DoorStatus",       "1"),
    "Hood Ajar":         ("HoodAjar",         "1"),
    "Trunk Ajar":        ("TrunkAjar",        "1"),
    "Theme":             ("ThemeID",          "0"),
    "Turn Signal Left":  ("TurnLeft",         "1"),
    "Turn Signal Right": ("TurnRight",        "1"),
    "High Beam":         ("HighBeam",         "1"),
    "Low Beam":          ("LowBeam",          "1"),
    "Hazard":            ("HazardActive",     "1"),
    "Rear Fog":          ("RearFog",          "1"),
    "Front Fog":         ("FrontFog",         "1"),
    "Auto Headlight":    ("AutoHead",         "1"),
    "Ambient Light":     ("AmbientZone",      "2"),
    "Window":            ("WindowStatus",     "1"),
    "Wiper":             ("WiperSpeed",       "2"),
    "Rear Defroster":    ("RearDefrost",      "1"),
    "Seat Heater":       ("SeatHeatLevel",    "2"),
    "Exterior Temp":     ("AmbientTemp_C",    "22"),
    "Date and Time":     ("UTCTimestamp",     "1700000000"),
    "Compass":           ("CompassBearing",   "180"),
    "Cruise Control":    ("CCSetSpeed_kmh",   "100"),
    "Adaptive CC":       ("ACCGapLevel",      "2"),
    "Lane Departure":    ("LDWAlert",         "1"),
    "Forward Collision": ("FCWAlert",         "1"),
    "AEB":               ("AEBActive",        "1"),
    "Blind Spot Left":   ("BSM_Left",         "1"),
    "Blind Spot Right":  ("BSM_Right",        "1"),
    "Traffic Sign":      ("SpeedLimitKmh",    "50"),
    "Rear Cross Traffic":("RCTAAlert",        "1"),
    "360 Camera":        ("CameraFeed",       "1"),
    "Park Sensor":       ("ParkDist_cm",      "80"),
    "Navigation":        ("NavInstruction",   "1"),
    "Speed-Limit Overlay":("SpeedLimit",      "50"),
    "POI Distance":      ("POIDist_m",        "500"),
    "ETA Display":       ("ETASeconds",       "1800"),
    "Road Name":         ("RoadName",         "1"),
    "MIL Lamp":          ("MILStatus",        "1"),
    "Service Reminder":  ("ServiceDueKm",     "5000"),
    "Welcome":           ("PowerMode",        "2"),
    "Exit Animation":    ("PowerMode",        "0"),
    "Power Mode":        ("PowerMode",        "2"),
    "Software Version":  ("SwVersion",        "1"),
    "VIN Display":       ("VIN",              "1"),
    "Diagnostic Mode":   ("DiagMode",         "1"),
    "Brightness":        ("Brightness",       "80"),
    "NvM":               ("NvMStatus",        "1"),
    "Language":          ("LangConfig",       "0"),
    "Multi-Function":    ("MFDPage",          "1"),
    "Warning Manager":   ("WarningPriority",  "2"),
    "DTC Logging":       ("DTCStatus",        "1"),
    "E2E":               ("E2EStatus",        "1"),
    "NM State":          ("NMState",          "1"),
    "Multicore":         ("CoreStatus",       "1"),
    "Warning Priority":  ("WarnPriority",     "2"),
    "Speedo Timing":     ("VehicleSpeed",     "120.0"),
    "Boot Time":         ("PowerMode",        "2"),
    "Frame Rate":        ("FrameRate",        "60"),
    "SOME/IP Latency":   ("SomeIPLatency_ms", "3"),
    "Day/Night Mode":    ("AmbientLux",       "50"),
    "IGN-ON":            ("PowerMode",        "3"),
    "Signal Timeout":    ("SignalValid",      "1"),
    "CAN Bus":           ("CANBusState",      "0"),
    "Wake-on-CAN":       ("WakeSource",       "1"),
    "Sleep":             ("SleepReady",       "1"),
    "Quick Boot":        ("BootAsset",        "1"),
    "Rendering Budget":  ("FrameTime_us",     "14000"),
    "SOME/IP SD":        ("SDState",          "1"),
    "OBD-II":            ("OBDResponse_ms",   "30"),
    "SoC Gauge":         ("HVSoC_pct",        "75"),
    "Charge Status":     ("ChargeState",      "2"),
    "Electric Range":    ("ERange_km",        "200"),
    "Regen":             ("RegenPower_kW",     "15"),
    "EV Ready":          ("EVReady",          "1"),
    "HV Thermal":        ("HVTemp_C",         "80"),
    "Plug-In":           ("ChargeConnected",  "0"),
    "Energy Flow":       ("EnergyFlow",       "1"),
    "V2G Status":        ("V2GState",         "4"),
    "SecOC":             ("SecOCFail",        "1"),
    "UN R155":           ("SecOCViolation",   "1"),
    "FvM":               ("FvMReset",         "1"),
    "DID 0xDA11":        ("SecOCCounter",     "5"),
    "CryptoSWC":         ("CryptoStatus",     "1"),
    "OTA Security":      ("OTASignValid",     "1"),
    "eCall":             ("eCallTrigger",     "1"),
    "GLOSA":             ("GLOSASpeed_kmh",   "60"),
    "Road Hazard":       ("HazardAlert",      "1"),
    "AUTOSAR E2E":       ("E2EStatus",        "1"),
    "AUTOSAR NM":        ("NMBusState",       "1"),
    "AUTOSAR NvM":       ("NvMWriteAll",      "1"),
    "AUTOSAR DEM":       ("DEMEventStatus",   "1"),
    "AUTOSAR DCM":       ("DCMSession",       "1"),
    "AUTOSAR ComM":      ("ComMState",        "1"),
}

def _derive_signal(short_name: str, can_msg: str):
    """Return (signal_name, nominal_value) for a VF short name."""
    for key, (sig, val) in _SIGNAL_MAP.items():
        if key.lower() in short_name.lower():
            return sig, val
    # fallback: camelCase from short_name
    sig = short_name.replace(" ", "").replace("-", "") + "Signal"
    return sig, "1"


# ── Acceptance criteria derivation ───────────────────────────────────────────
def _acceptance_criteria(desc: str, asil: str, category: str) -> str:
    """Derive a short formal acceptance criteria string from description."""
    desc_l = desc.lower()
    # Look for timing constraints
    t = re.search(r'[≤<](\d+)\s*ms', desc)
    if t:
        ms = t.group(1)
        return f"output_valid_within_{ms}ms"
    # Percentage threshold warnings
    p = re.search(r'[<>]\s*(\d+)\s*%', desc)
    if p:
        pct = p.group(1)
        if "warn" in desc_l or "critical" in desc_l:
            return f"warn_active_when_pct_lt_{pct}"
        return f"output_valid_range_0_to_100pct"
    # Temperature thresholds
    if re.search(r'[>°]\s*(\d+).*°?c', desc_l):
        m = re.search(r'>(\d+).*°?c', desc_l)
        if m:
            return f"warn_active_when_temp_gt_{m.group(1)}c"
    # Voltage thresholds
    if "v" in desc_l and re.search(r'<[\d.]+\s*v', desc_l):
        return "warn_active_when_voltage_out_of_range"
    # Pressure thresholds
    if "mbar" in desc_l or "kpa" in desc_l:
        return "warn_active_when_pressure_below_threshold"
    # Boot/animation timing
    if "1200 ms" in desc_l or "1200ms" in desc_l:
        return "output_valid_within_1200ms"
    if "500 ms" in desc_l or "500ms" in desc_l:
        return "output_valid_within_500ms"
    if "2 s" in desc_l or "2s" in desc_l:
        return "output_valid_within_2000ms"
    if "100 ms" in desc_l or "100ms" in desc_l:
        return "output_valid_within_100ms"
    if "20 ms" in desc_l or "20ms" in desc_l:
        return "output_valid_within_20ms"
    if "5 ms" in desc_l or "5ms" in desc_l:
        return "output_valid_within_5ms"
    # Warning keywords
    if "warn" in desc_l or "fault" in desc_l or "alert" in desc_l:
        return "warn_active_on_fault_condition"
    # Persist / NvM
    if "nvm" in desc_l or "persist" in desc_l:
        return "value_persisted_across_power_cycle"
    # CRC / E2E
    if "crc" in desc_l or "e2e" in desc_l or "cmac" in desc_l:
        return "frame_protection_verified_per_profile"
    # Safety / ASIL-B display
    if asil == "B":
        return "output_valid_within_50ms_asil_b"
    if asil == "A":
        return "output_valid_within_100ms_asil_a"
    return "output_valid_in_operational_range"


# ── State machine derivation ──────────────────────────────────────────────────
FSM_TIMEOUT  = "IDLE->ACTIVE:valid_input|ACTIVE->TIMEOUT:no_update_500ms|TIMEOUT->ACTIVE:valid_input"
FSM_WARNING  = "NORMAL->WARNING:threshold_exceeded|WARNING->NORMAL:threshold_cleared"
FSM_BOOT     = "OFF->STARTUP:ign_on|STARTUP->RUNNING:first_frame|RUNNING->SLEEP:ign_off"
FSM_ACTIVE   = "ACTIVE"

def _state_machine(desc: str, asil: str, category: str, short_name: str) -> str:
    desc_l = desc.lower()
    name_l = short_name.lower()
    # Boot/power sequences
    if category in ("SYS",) and any(x in name_l for x in ("boot", "welcome", "exit", "power mode", "ign")):
        return FSM_BOOT
    if "boot" in name_l or "wake" in name_l or "sleep" in name_l:
        return FSM_BOOT
    # Threshold-based warnings
    if ("warn" in desc_l or "fault" in desc_l or "threshold" in desc_l
            or "critical" in desc_l or "alert" in desc_l or "<" in desc or ">" in desc):
        if asil in ("A", "B"):
            return FSM_WARNING
    # Timing-sensitive ASIL-B display VFs
    if asil == "B" and category in ("PWR", "SAF", "PFM", "AUT"):
        return FSM_TIMEOUT
    # ASIL-A with timeout
    if asil == "A" and re.search(r'\d+\s*ms', desc_l):
        return FSM_TIMEOUT
    # Simple QM display
    return FSM_ACTIVE


def _parse_vf_csv(path: pathlib.Path) -> tuple[list, list]:
    """Parse VF requirements CSV robustly — Description may contain commas."""
    # Header row: 10 known fields
    FIELDS = ["VF_ID","Category","Short_Name","Description","ASIL",
              "SOME_IP_Service","CAN_Message","Cycle_ms","Test_Cases","SWC"]
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        lines = f.readlines()
    for line in lines:
        line = line.rstrip("\n\r")
        if not line or line.startswith("VF_ID"):
            continue
        parts = line.split(",")
        if len(parts) < 10:
            continue
        # VF_ID, Category, Short_Name are fields 0,1,2 (no commas)
        # Last 6 fields: ASIL, SOME_IP, CAN_MSG, Cycle_ms, Test_Cases, SWC (no commas)
        vf_id    = parts[0].strip()
        category = parts[1].strip()
        short    = parts[2].strip()
        asil     = parts[-6].strip()
        some_ip  = parts[-5].strip()
        can_msg  = parts[-4].strip()
        cycle    = parts[-3].strip()
        tcs      = parts[-2].strip()
        swc      = parts[-1].strip()
        # Description = everything between short_name and asil
        desc = ",".join(parts[3:-6]).strip()
        rows.append({
            "VF_ID": vf_id, "Category": category, "Short_Name": short,
            "Description": desc, "ASIL": asil, "SOME_IP_Service": some_ip,
            "CAN_Message": can_msg, "Cycle_ms": cycle, "Test_Cases": tcs,
            "SWC": swc,
        })
    return rows, FIELDS


def main():
    rows, orig_fields = _parse_vf_csv(SRC)

    rows.sort(key=lambda r: r["VF_ID"])

    new_fields = list(orig_fields) + [
        "Acceptance_Criteria", "State_Machine",
        "Nominal_Input_Signal", "Nominal_Input_Value"
    ]

    with open(DST, "w", newline="", encoding="utf-8") as f:
        f.write("# Generated by tools/01_extend_requirements.py from ic_vf_requirements.csv\n")
        writer = csv.DictWriter(f, fieldnames=new_fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            sig, val = _derive_signal(row["Short_Name"], row["CAN_Message"])
            row["Acceptance_Criteria"]   = _acceptance_criteria(row["Description"], row["ASIL"], row["Category"])
            row["State_Machine"]         = _state_machine(row["Description"], row["ASIL"], row["Category"], row["Short_Name"])
            row["Nominal_Input_Signal"]  = sig
            row["Nominal_Input_Value"]   = val
            # Drop None key (extra CSV fields from unquoted commas in description)
            row.pop(None, None)
            writer.writerow(row)

    print(f"[01] Wrote {len(rows)} rows → {DST.relative_to(ROOT.parent.parent)}")


if __name__ == "__main__":
    main()
