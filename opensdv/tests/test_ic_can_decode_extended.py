"""Instrument-cluster CAN decoding of the extended messages, checked against the DBC.

Frames are built from use_cases/cruise_control/02_network_db/cruise_control.dbc with cantools, decoded
by the C decoder used in the cluster (09_vecu/ic_display/can_decode.c), and compared field by field.
Requirements covered (the decode half of each; rendering is covered by the feature-loop runs):
SW-IC-006 TelltaleMask2, SW-IC-007 NavExtended, SW-IC-008 EVStatus, SW-IC-009 HVACStatus,
SW-IC-010 IC_Extended, SW-IC-012 LaneStatus, SW-IC-013 MediaStatus, SW-IC-014 WarningPack,
SW-IC-015 TripData, SW-IC-016 MaintenanceStatus, SW-IC-017 SafetyPack, SW-IC-018 VehicleInfo.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

cantools = pytest.importorskip("cantools")
UC = Path(__file__).parents[2] / "use_cases/cruise_control"
DBC = UC / "02_network_db/cruise_control.dbc"

# requirement, DBC message, {DBC signal: IcSignals field}
CASES = [
    ("SW-IC-007", "NavExtended", {"NavMode2": "nav_mode", "SpeedLimit": "nav_speed_limit", "ETASeconds": "nav_eta_s",
                                  "NavDistance_m": "nav_distance_m"}),
    ("SW-IC-008", "EVStatus", {"ERange_km": "ev_range_km", "EVReady": "ev_ready", "RegenPower_kW": "ev_regen_kw"}),
    ("SW-IC-009", "HVACStatus", {"HvacSetpoint_C": "hvac_setpoint_c", "HvacFanSpeed": "hvac_fan_speed",
                                 "HvacAcOn": "hvac_ac_on", "AmbientTemp_C": "ambient_temp_c"}),
    ("SW-IC-012", "LaneStatus", {"LDW_Left": "ldw_left", "LDW_Right": "ldw_right", "LKA_Active": "lka_active",
                                 "LaneOffset_cm": "lane_offset_cm", "LaneConf_pct": "lane_conf_pct"}),
    ("SW-IC-013", "MediaStatus", {"MediaSource": "media_source", "MediaPlayState": "media_play",
                                  "MediaVolume": "media_volume", "MediaTrackID": "media_track_id"}),
    ("SW-IC-014", "WarningPack", {"WarnActive": "warn_active", "WarnPriority": "warn_priority", "WarnCode": "warn_code",
                                  "WarnBlink": "warn_blink", "WarnCategory": "warn_category", "WarnCount": "warn_count",
                                  "WarnIndex": "warn_index"}),
    ("SW-IC-015", "TripData", {"TripDist_m": "trip_dist_m", "AvgSpeed_kph": "trip_avg_kph",
                               "FuelEcon_dL100": "trip_fuel_dL", "TripTime_s": "trip_time_s"}),
    ("SW-IC-016", "MaintenanceStatus", {"ServiceDue_km": "svc_due_km", "OilLife_pct": "oil_life_pct",
                                        "NextSvcType": "next_svc_type"}),
    ("SW-IC-017", "SafetyPack", {"SeatbeltDriver": "sbelt_driver", "SeatbeltPass": "sbelt_pass", "DoorFL": "door_fl",
                                 "DoorFR": "door_fr", "DoorRL": "door_rl", "DoorRR": "door_rr",
                                 "TrunkOpen": "trunk_open", "AirbagFault": "airbag_fault"}),
    ("SW-IC-018", "VehicleInfo", {"Odometer_km": "odometer_km", "Heading_deg": "heading_deg"}),
    ("SW-IC-010", "IC_Extended", {"EngineRPM": "rpm"}),
]


# The decoder keeps these in raw units (signals.h documents trip_fuel_dL as tenths of L/100 km).
RAW_FIELDS = {"FuelEcon_dL100"}


def _pick(sig):
    """A value that exercises the field: not the minimum, not the maximum, distinct per signal."""
    lo = sig.minimum if sig.minimum is not None else 0
    hi = sig.maximum if sig.maximum is not None else (2 ** sig.length - 1) * sig.scale + sig.offset
    if sig.length == 1:
        return 1
    v = lo + (hi - lo) / 3.0
    return int(round(v)) if sig.scale == 1 else round(v / sig.scale) * sig.scale


@pytest.fixture(scope="module")
def dump(tmp_path_factory):
    if shutil.which("gcc") is None:
        pytest.skip("gcc not installed")
    ic = UC / "09_vecu/ic_display"
    ohmi = Path(__file__).parents[1]
    inc = [f"-I{p}" for p in (ic, UC / "06_src/include", UC / "06_src/BSW/ComStack", UC / "06_src/BSW/MCAL",
                              UC / "06_src/RTE", ohmi / "openhmi", ohmi / "vmcal")]
    exe = tmp_path_factory.mktemp("dec") / "dump"
    b = subprocess.run(["gcc", "-B/usr/bin", *inc, str(UC / "07_unit_tests/c/can_decode_dump.c"), str(ic / "can_decode.c"),
                        "-o", str(exe)], capture_output=True, text=True)
    assert b.returncode == 0, b.stderr[-2000:]

    def run(frame_id, data):
        r = subprocess.run([str(exe)], input=f"{frame_id} {data.hex()}\n", capture_output=True, text=True, check=True)
        return dict(kv.split("=") for kv in r.stdout.split())
    return run


@pytest.mark.parametrize("req,msg_name,fields", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_cluster_decodes_message_as_the_dbc_defines_it(dump, req, msg_name, fields):
    db = cantools.database.load_file(str(DBC))
    msg = db.get_message_by_name(msg_name)
    values = {s.name: _pick(s) for s in msg.signals}
    got = dump(msg.frame_id, bytes(msg.encode(values)))
    assert got["ok"] == "1", f"{req}: frame {msg.frame_id} not recognised"
    for sig_name, field in fields.items():
        want = values[sig_name]
        if sig_name in RAW_FIELDS:
            want = want / db.get_message_by_name(msg_name).get_signal_by_name(sig_name).scale
        assert int(got[field]) == int(round(want)), f"{req} {msg_name}.{sig_name}->{field}: want {want}, got {got[field]}"


def test_sw_ic_006_telltale_mask2_bits_follow_the_dbc(dump):
    """SW-IC-006: each TelltaleMask2 flag lands on its own bit of tt_mask2."""
    db = cantools.database.load_file(str(DBC))
    msg = db.get_message_by_name("TelltaleMask2")
    names = [s.name for s in sorted(msg.signals, key=lambda s: s.start)]
    for bit, name in enumerate(names):
        values = {n: 0 for n in names}
        values[name] = 1
        got = dump(msg.frame_id, bytes(msg.encode(values)))
        assert int(got["tt_mask2"]) == 1 << bit, f"SW-IC-006 {name} should set bit {bit}, mask={got['tt_mask2']}"
