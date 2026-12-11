"""
test_sdv_stack_smoke.py — Smoke tests for the SDV simulation stack

Validates that all simulator modules can instantiate, build PDUs,
and encode/decode round-trips without touching real network/CAN.
"""
import struct
import sys
import os

# Allow importing simulators without installing as packages
SIM_DIR = os.path.join(os.path.dirname(__file__),
                       "../../10_simulation")
ZONAL_DIR = os.path.join(SIM_DIR, "zonal")
sys.path.insert(0, SIM_DIR)
sys.path.insert(0, ZONAL_DIR)

import pytest

# ── Import all simulators ─────────────────────────────────────────────────────

def test_zonal_a_import():
    import zonal_controller_a as za
    assert za.SVC_VEHICLE_DYN == 0x0101
    assert za.SVC_POWERTRAIN  == 0x0102
    assert za.SVC_SAFETY_WARN == 0x0103
    assert za.SVC_ADAS        == 0x0106


def test_zonal_b_import():
    import zonal_controller_b as zb
    assert zb.SVC_BODY_STATUS == 0x0104
    assert zb.SVC_TPMS_STATUS == 0x0105


def test_zonal_c_import():
    import zonal_controller_c as zc
    assert zc.SVC_POWER_MODE == 0x0107


def test_ivi_import():
    import ivi_simulator as ivi
    assert ivi.SVC_IVI_HMI == 0x0108


def test_telematics_import():
    import telematics_simulator as tel
    assert tel.SVC_TELEMATICS == 0x0109


# ── PDU build smoke tests ─────────────────────────────────────────────────────

def test_zonal_a_vehicle_dynamics_pdu():
    import zonal_controller_a as za
    state = za.ZoneAState()
    state.vehicle_speed_kmh = 120.0
    state.engine_rpm = 3000.0
    pdu = za._build_vehicle_dynamics(state)
    # SOME/IP header = 16 bytes, verify service_id in first 2 bytes
    assert len(pdu) >= 16
    svc_id = struct.unpack_from(">H", pdu, 0)[0]
    assert svc_id == za.SVC_VEHICLE_DYN
    evt_id = struct.unpack_from(">H", pdu, 2)[0]
    assert evt_id == za.EVT_VEH_DYN
    # decode speed from payload (bytes 16-17)
    spd_raw = struct.unpack_from(">H", pdu, 16)[0]
    assert abs(spd_raw * 0.01 - 120.0) < 0.1


def test_zonal_a_safety_pdu_abs_fault():
    import zonal_controller_a as za
    state = za.ZoneAState()
    state.abs_fault = True
    state.brake_fault = True
    pdu = za._build_safety_warnings(state)
    assert len(pdu) >= 16
    flags0 = pdu[16]
    assert flags0 & 0x01  # abs_fault bit 0
    assert flags0 & 0x40  # brake_fault bit 6


def test_zonal_b_tpms_low_pressure():
    import zonal_controller_b as zb
    state = zb.ZoneBState()
    state.tire_fl_kpa = 160   # low
    state.tpms_warning = 1
    pdu = zb._build_tpms_status(state)
    assert len(pdu) >= 16
    svc_id = struct.unpack_from(">H", pdu, 0)[0]
    assert svc_id == zb.SVC_TPMS_STATUS
    fl_raw = struct.unpack_from(">H", pdu, 16)[0]
    assert fl_raw == 160


def test_zonal_b_body_door_flags():
    import zonal_controller_b as zb
    state = zb.ZoneBState()
    state.door_fl = True
    state.door_rr = True
    pdu = zb._build_body_status(state)
    door_byte = pdu[16]
    assert door_byte & 0x01   # FL
    assert door_byte & 0x08   # RR


def test_zonal_c_power_mode_pdu():
    import zonal_controller_c as zc
    import time
    state = zc.ZoneCState()
    state.power_mode = 3   # Run
    state.ignition_on = True
    pdu = zc._build_power_mode(state)
    assert len(pdu) >= 16
    svc_id = struct.unpack_from(">H", pdu, 0)[0]
    assert svc_id == zc.SVC_POWER_MODE
    mode_byte = pdu[16]
    assert mode_byte == 3


def test_ivi_nav_pdu():
    import ivi_simulator as ivi
    sim = ivi.IVISimulator(dry_run=True)
    sim.apply_scenario("nav")
    pdu = sim._build_nav_event()
    assert len(pdu) >= 16
    svc_id = struct.unpack_from(">H", pdu, 0)[0]
    assert svc_id == ivi.SVC_IVI_HMI
    evt_id = struct.unpack_from(">H", pdu, 2)[0]
    assert evt_id == ivi.EVT_NAV
    nav_active = pdu[16] & 0x01
    assert nav_active == 1


def test_ivi_media_pdu():
    import ivi_simulator as ivi
    sim = ivi.IVISimulator(dry_run=True)
    sim.apply_scenario("media")
    pdu = sim._build_media_event()
    assert len(pdu) >= 20
    evt_id = struct.unpack_from(">H", pdu, 2)[0]
    assert evt_id == ivi.EVT_MEDIA


def test_telematics_pdu():
    import telematics_simulator as tel
    sim = tel.TelematicsSimulator(dry_run=True)
    sim.apply_scenario("ota_download")
    pdu = sim._build_telematics_event()
    assert len(pdu) >= 16
    svc_id = struct.unpack_from(">H", pdu, 0)[0]
    assert svc_id == tel.SVC_TELEMATICS
    flags = pdu[16]
    assert flags & 0x01   # ota_active bit


# ── CAN decode smoke tests ────────────────────────────────────────────────────

def test_zonal_a_decode_speed():
    import zonal_controller_a as za
    state = za.ZoneAState()
    # Encode 80.0 km/h as 8000 raw (0.01 factor)
    data = struct.pack(">HHH H", 8000, 8000, 8000, 0)
    za._decode_speed(data, state)
    assert abs(state.vehicle_speed_kmh - 80.0) < 0.1


def test_zonal_a_decode_engine():
    import zonal_controller_a as za
    state = za.ZoneAState()
    # RPM=2000 → raw=8000; coolant=90°C → raw=130; oil=400mbar → raw=100
    data = struct.pack(">HH BB H", 8000, 1000, 130, 100, 0)
    za._decode_engine(data, state)
    assert abs(state.engine_rpm - 2000.0) < 1.0
    assert abs(state.coolant_temp_c - 90.0) < 1.0
    assert abs(state.oil_pressure_mbar - 400.0) < 1.0


def test_zonal_a_decode_safety_flags():
    import zonal_controller_a as za
    state = za.ZoneAState()
    # Set abs_fault=1 (bit0), esc_active=1 (bit2), srs_fault=1 (bit4)
    data = bytes([0b00010101, 0x00, 0, 0, 0, 0, 0, 0])
    za._decode_safety(data, state)
    assert state.abs_fault  == True
    assert state.esc_active == True
    assert state.srs_fault  == True
    assert state.brake_fault == False


def test_zonal_b_decode_tpms():
    import zonal_controller_b as zb
    state = zb.ZoneBState()
    # 220 kPa / 4 = 55 raw; 160 kPa / 4 = 40 raw
    data = bytes([55, 55, 40, 55, 0, 0, 0, 0])
    zb._decode_tpms_can(data, state)
    assert state.tire_fl_kpa == 220
    assert state.tire_rl_kpa == 160
    assert state.tpms_warning == 1   # 160 < 200 → LowPressure


# ── Service ID coverage check ─────────────────────────────────────────────────

def test_someip_service_catalog_complete():
    """Verify all 10 services from ic_services.json are covered by simulator modules."""
    import json
    catalog_path = os.path.join(
        os.path.dirname(__file__),
        "../../02_network_db/someip/ic_services.json")
    with open(catalog_path) as f:
        catalog = json.load(f)
    svc_ids = {int(s["service_id"], 16) for s in catalog["services"]}
    # Simulators cover: 0x0101-0x0109 (Diagnostics 0x010A is IC vECU itself)
    expected = {0x0101, 0x0102, 0x0103, 0x0104, 0x0105, 0x0106, 0x0107, 0x0108, 0x0109}
    assert expected.issubset(svc_ids), f"Missing from catalog: {expected - svc_ids}"
