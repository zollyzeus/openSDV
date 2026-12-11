#!/usr/bin/env python3
"""
generate_rte.py — Phase 4 of the openSDV roadmap: generate RTE port-access stubs from
CruiseControl_System.arxml for every SWC, writing Rte_Type.h + one Rte_<Swc>.h/.c pair per SWC
into use_cases/cruise_control/06_src/RTE/ (previously an empty folder — the clearest sign of the
"AUTOSAR layering is folder names only" gap the audit found).

The signal_map below is the explicit, hand-verified mapping from each interface's ARXML data
element to the Can_Com.h field it is actually backed by — several do NOT follow a naming
convention (e.g. CC_WarningLevel -> cc_warning, CC_HMI_Command -> hmi_command), which is exactly
why opensdv/codegen/rte_gen.py requires this mapping explicitly rather than guessing at it.

Usage: python3 use_cases/cruise_control/03_arxml/generate_rte.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT))

from opensdv.codegen import rte_gen, rte_sched_gen  # noqa: E402
from opensdv.core import arxml_validate  # noqa: E402
from opensdv.core import arxml_swc  # noqa: E402

ARXML_PATH = HERE / "CruiseControl_System.arxml"
OUT_DIR = HERE.parent / "06_src" / "RTE"

SOURCE_NAME = "use_cases/cruise_control/03_arxml/CruiseControl_System.arxml"

# (interface short name, data element short name) -> Can_Com.h CanComBuffer_T field name.
SIGNAL_MAP = {
    ("SRI_VehicleSpeed", "VehicleSpeed"): "vehicle_speed",
    ("SRI_BrakePedal", "BrakePedal"): "brake_pedal",
    ("SRI_CC_Command", "CCActive"): "cc_active",
    ("SRI_CC_Command", "CC_SetSpeed"): "cc_set_speed",
    ("SRI_CC_Command", "CC_State"): "cc_state",
    ("SRI_CC_Command", "CC_WarningLevel"): "cc_warning",
    ("SRI_CC_HMI", "CC_HMI_Command"): "hmi_command",
    ("SRI_CC_HMI", "CC_HMI_SetSpeed"): "hmi_set_speed",
    ("SRI_ActualSpeed", "ActualSpeed"): "actual_speed",
    ("SRI_IC_Display", "IC_CC_State"): "ic_cc_state",
    ("SRI_IC_Display", "IC_SetSpeed"): "ic_set_speed",
    ("SRI_IC_Display", "IC_ActualSpeed"): "ic_actual_speed",
    ("SRI_IC_Display", "IC_Warning"): "ic_warning",
    # Feature signals added from ARXML; backing fields appended to CanComBuffer_T.
    ("SRI_TelltalePack2", "ABSFault"): "abs_fault",
    ("SRI_TelltalePack2", "ESCActive"): "esc_active",
    ("SRI_TelltalePack2", "TPMSFault"): "tpms_fault",
    ("SRI_TelltalePack2", "HSAActive"): "hsa_active",
    ("SRI_TelltalePack2", "RearFog"): "rear_fog",
    ("SRI_TelltalePack2", "FrontFog"): "front_fog",
    ("SRI_NavExtended", "NavMode2"): "nav_mode2",
    ("SRI_NavExtended", "SpeedLimit"): "speed_limit",
    ("SRI_NavExtended", "ETASeconds"): "eta_seconds",
    ("SRI_NavExtended", "NavDistance_m"): "nav_distance_m",
    ("SRI_EVStatus", "ERange_km"): "e_range_km",
    ("SRI_EVStatus", "EVReady"): "ev_ready",
    ("SRI_EVStatus", "RegenPower_kW"): "regen_power_k_w",
    ("SRI_HVACStatus", "HvacSetpoint_C"): "hvac_setpoint_c",
    ("SRI_HVACStatus", "HvacFanSpeed"): "hvac_fan_speed",
    ("SRI_HVACStatus", "HvacAcOn"): "hvac_ac_on",
    ("SRI_HVACStatus", "AmbientTemp_C"): "ambient_temp_c",
    ("SRI_GearPRNDL", "GearPos"): "gear_pos",
    ("SRI_LaneStatus", "LDW_Left"): "ldw_left",
    ("SRI_LaneStatus", "LDW_Right"): "ldw_right",
    ("SRI_LaneStatus", "LKA_Active"): "lka_active",
    ("SRI_LaneStatus", "LKA_Override"): "lka_override",
    ("SRI_LaneStatus", "LaneOffset_cm"): "lane_offset_cm",
    ("SRI_LaneStatus", "LaneConf_pct"): "lane_conf_pct",
    ("SRI_MediaStatus", "MediaSource"): "media_source",
    ("SRI_MediaStatus", "MediaPlayState"): "media_play_state",
    ("SRI_MediaStatus", "MediaVolume"): "media_volume",
    ("SRI_MediaStatus", "MediaTrackID"): "media_track_id",
    ("SRI_WarningPack", "WarnActive"): "warn_active",
    ("SRI_WarningPack", "WarnPriority"): "warn_priority",
    ("SRI_WarningPack", "WarnCode"): "warn_code",
    ("SRI_WarningPack", "WarnAckReq"): "warn_ack_req",
    ("SRI_WarningPack", "WarnBlink"): "warn_blink",
    ("SRI_WarningPack", "WarnCategory"): "warn_category",
    ("SRI_WarningPack", "WarnCount"): "warn_count",
    ("SRI_WarningPack", "WarnIndex"): "warn_index",
    ("SRI_TripData", "TripDist_m"): "trip_dist_m",
    ("SRI_TripData", "AvgSpeed_kph"): "avg_speed_kph",
    ("SRI_TripData", "FuelEcon_dL100"): "fuel_econ_d_l100",
    ("SRI_TripData", "TripTime_s"): "trip_time_s",
    ("SRI_MaintenanceStatus", "ServiceDue_km"): "service_due_km",
    ("SRI_MaintenanceStatus", "OilLife_pct"): "oil_life_pct",
    ("SRI_MaintenanceStatus", "NextSvcType"): "next_svc_type",
    ("SRI_SafetyPack", "SeatbeltDriver"): "seatbelt_driver",
    ("SRI_SafetyPack", "SeatbeltPass"): "seatbelt_pass",
    ("SRI_SafetyPack", "DoorFL"): "door_fl",
    ("SRI_SafetyPack", "DoorFR"): "door_fr",
    ("SRI_SafetyPack", "DoorRL"): "door_rl",
    ("SRI_SafetyPack", "DoorRR"): "door_rr",
    ("SRI_SafetyPack", "TrunkOpen"): "trunk_open",
    ("SRI_SafetyPack", "AirbagFault"): "airbag_fault",
    ("SRI_VehicleInfo", "Odometer_km"): "odometer_km",
    ("SRI_VehicleInfo", "Heading_deg"): "heading_deg",
    # PowerStateSWC interfaces (VF-071/072/073 — not yet backed by Can_Com.h fields)
    ("SRI_PowerMode", "PowerMode"): "power_mode",
    ("SRI_PowerModeDisplay", "PowerModeDisplay"): "power_mode_display",
    ("SRI_NM_State", "NM_State"): "nm_state",
}


def main():
    text = ARXML_PATH.read_text()
    swcs = arxml_swc.parse_swcs(text)
    interfaces = arxml_swc.parse_interfaces(text)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "Rte_Type.h").write_text(rte_gen.generate_rte_type_header())
    print(f"Wrote {OUT_DIR / 'Rte_Type.h'}")

    for f in arxml_validate.validate(text):
        if f.severity != "info":
            print(f"  [{f.severity}] {f.code}: {f.message}")
    (OUT_DIR / "Rte_Sched.c").write_text(rte_sched_gen.generate_sched_source(swcs, SOURCE_NAME))
    print(f"Wrote {OUT_DIR / 'Rte_Sched.c'}")

    skipped = []
    for name, swc in sorted(swcs.items()):
        header = rte_gen.generate_rte_header(swc, interfaces, source_name=SOURCE_NAME)
        try:
            source = rte_gen.generate_rte_source(swc, interfaces, SIGNAL_MAP, source_name=SOURCE_NAME)
        except KeyError as e:
            # Strict generator stays strict; report per SWC, keep going, fail at the end.
            n = str(e).count("(") - 1
            print(f"  [error] SKIPPED {name}: unmapped signals ({n} data elements, first: "
                  f"{str(e)[str(e).find('['):][:80]}...)")
            skipped.append(name)
            continue
        (OUT_DIR / f"Rte_{name}.h").write_text(header)
        (OUT_DIR / f"Rte_{name}.c").write_text(source)
        print(f"Wrote {OUT_DIR / f'Rte_{name}.h'} and .c "
              f"({len(swc.ports)} ports, "
              f"{sum(1 for _ in rte_gen._port_elements(swc, interfaces))} functions)")
    return skipped


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
