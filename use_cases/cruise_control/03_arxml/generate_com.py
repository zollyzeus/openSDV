#!/usr/bin/env python3
"""generate_com.py — DBC -> Com_Cfg.h/.c (unpack/pack between CAN frames and g_can_bus).

Core cruise-control frames come from 02_network_db/cruise_control.dbc. The cluster DBC
(02_network_db/ic_signals/ic_cluster.dbc) contributes only the signals whose meaning and unit
match an ARXML data element exactly; everything else in the ARXML has no CAN source and is
listed in the coverage report (these are carried over SOME/IP or are not modelled on CAN yet).
Values are stored raw (no factor/offset), like 09_vecu/cc_vecu/cc_can.c.

Usage: python3 use_cases/cruise_control/03_arxml/generate_com.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[2]))

from opensdv.codegen import com_gen  # noqa: E402

DBC_DIR = HERE.parent / "02_network_db"
OUT_DIR = HERE.parent / "06_src" / "BSW" / "ComStack"
NODE = "CruiseControl"

CORE_MAP = {
    ("VehicleSpeed", "VehicleSpeed"): "vehicle_speed",
    ("BrakePedal", "BrakePedal"): "brake_pedal",
    ("CC_Command", "CCActive"): "cc_active",
    ("CC_Command", "CC_SetSpeed"): "cc_set_speed",
    ("CC_Command", "CC_State"): "cc_state",
    ("CC_Command", "CC_WarningLevel"): "cc_warning",
    ("CC_HMI", "CC_HMI_Command"): "hmi_command",
    ("CC_HMI", "CC_HMI_SetSpeed"): "hmi_set_speed",
    ("ActualSpeed", "ActualSpeed"): "actual_speed",
    ("IC_Display", "IC_CC_State"): "ic_cc_state",
    ("IC_Display", "IC_SetSpeed"): "ic_set_speed",
    ("IC_Display", "IC_ActualSpeed"): "ic_actual_speed",
    ("IC_Display", "IC_Warning"): "ic_warning",
}
# Cluster DBC -> ARXML elements with matching meaning and raw unit (1 raw = 1 element unit).
CLUSTER_MAP = {
    ("Safety", "ABS_Fault"): "abs_fault",
    ("Safety", "ESC_Active"): "esc_active",
    ("TPMS", "TirePressure_Warning"): "tpms_fault",
    ("ADAS", "LKA_Active"): "lka_active",
    ("ADAS", "LDW_Left"): "ldw_left",
    ("ADAS", "LDW_Right"): "ldw_right",
    ("PowerMode", "PowerMode"): "power_mode",
    ("BodyTrip2", "TripTimeA"): "trip_time_s",
    ("BodyTrip2", "AvgSpeedA"): "avg_speed_kph",
}


def main():
    srcs = [(DBC_DIR / "cruise_control.dbc").read_text(),
            (DBC_DIR / "ic_signals" / "ic_cluster.dbc").read_text()]
    h, c = com_gen.generate(srcs, {**CORE_MAP, **CLUSTER_MAP}, NODE,
                            "02_network_db/cruise_control.dbc + ic_signals/ic_cluster.dbc")
    (OUT_DIR / "Com_Cfg.h").write_text(h)
    (OUT_DIR / "Com_Cfg.c").write_text(c)
    print(f"Wrote {OUT_DIR / 'Com_Cfg.h'} and Com_Cfg.c "
          f"({len(CORE_MAP)} core + {len(CLUSTER_MAP)} cluster signals)")


if __name__ == "__main__":
    main()
