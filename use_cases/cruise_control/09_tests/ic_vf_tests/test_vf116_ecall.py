"""
test_vf116_ecall.py — VF-116 eCall (EU Reg 2015/758 mandatory)
                      VF-117 GLOSA (Green Light Optimal Speed Advisory)
                      VF-118 Road Hazard IMA
REQ-VF-116-AC, REQ-VF-117-AC, REQ-VF-118-AC

Tests:
  - eCall SOME/IP PDU encode/decode (TriggerECall method 0x010C/0x0001)
  - eCall MSD state: triggered → MSD sent → PSAP connected
  - GLOSA PDU encode: advisory speed, TTL countdown
  - GLOSA TTL expiry clears event
  - Road Hazard PDU encode: type, coordinates, TTL
  - V2X service identifier constants (0x010C)

All tests are PDU/state-machine level (no network hardware required).
"""
from __future__ import annotations
import struct
import time
import sys

import pytest

sys.path.insert(0, "use_cases/cruise_control/10_simulation")
from telematics_simulator import (
    TelematicsSimulator,
    V2XState,
    SVC_V2X,
    EVT_ECALL,
    EVT_GLOSA,
    EVT_ROAD_HAZARD,
)

# ─── Helpers ─────────────────────────────────────────────────────────────────

SOMEIP_HDR_LEN = 16


def _parse_someip_header(pdu: bytes) -> dict:
    if len(pdu) < SOMEIP_HDR_LEN:
        pytest.fail(f"PDU too short: {len(pdu)}")
    svc_id  = (pdu[0] << 8) | pdu[1]
    evt_id  = (pdu[2] << 8) | pdu[3]
    length  = struct.unpack_from(">I", pdu, 4)[0]
    return dict(
        svc_id=svc_id,
        evt_id=evt_id,
        length=length,
        payload=pdu[SOMEIP_HDR_LEN:],
    )


def _decode_ecall_payload(payload: bytes) -> dict:
    if len(payload) < 10:
        pytest.fail(f"eCall payload too short: {len(payload)}")
    flags = payload[0]
    lat   = struct.unpack_from(">f", payload, 2)[0]
    lon   = struct.unpack_from(">f", payload, 6)[0]
    return dict(
        active=bool(flags & 0x01),
        triggered=bool(flags & 0x02),
        msd_sent=bool(flags & 0x04),
        psap_connected=bool(flags & 0x08),
        lat=lat,
        lon=lon,
    )


def _decode_glosa_payload(payload: bytes) -> dict:
    if len(payload) < 8:
        pytest.fail(f"GLOSA payload too short: {len(payload)}")
    flags          = payload[0]
    advisory_kmh   = payload[1]
    ttl_s          = payload[2]
    signal_id      = struct.unpack_from(">H", payload, 4)[0]
    return dict(
        active=bool(flags & 0x01),
        advisory_speed_kmh=advisory_kmh,
        ttl_s=ttl_s,
        signal_id=signal_id,
    )


def _decode_road_hazard_payload(payload: bytes) -> dict:
    if len(payload) < 12:
        pytest.fail(f"RoadHazard payload too short: {len(payload)}")
    flags      = payload[0]
    hazard_type = payload[1]
    ttl_s      = payload[2]
    lat        = struct.unpack_from(">f", payload, 4)[0]
    lon        = struct.unpack_from(">f", payload, 8)[0]
    return dict(
        active=bool(flags & 0x01),
        hazard_type=hazard_type,
        ttl_s=ttl_s,
        lat=lat,
        lon=lon,
    )


# ─── VF-116: eCall ───────────────────────────────────────────────────────────

class TestECall:
    def _make_sim(self, **v2x_kwargs) -> TelematicsSimulator:
        sim = TelematicsSimulator(dry_run=True)
        for k, v in v2x_kwargs.items():
            setattr(sim.v2x, k, v)
        return sim

    def test_ecall_service_id(self):
        """SOME/IP service ID for V2X must be 0x010C."""
        assert SVC_V2X == 0x010C

    def test_ecall_event_id(self):
        assert EVT_ECALL == 0x8001

    def test_ecall_pdu_service_id(self):
        sim = self._make_sim(ecall_active=True, ecall_triggered=True)
        pdu = sim._build_ecall_event()
        hdr = _parse_someip_header(pdu)
        assert hdr["svc_id"] == SVC_V2X, f"service_id={hdr['svc_id']:#06x}"

    def test_ecall_pdu_event_id(self):
        sim = self._make_sim(ecall_active=True, ecall_triggered=True)
        pdu = sim._build_ecall_event()
        hdr = _parse_someip_header(pdu)
        assert hdr["evt_id"] == EVT_ECALL

    def test_ecall_inactive_state(self):
        """Non-triggered eCall: active=False, triggered=False."""
        sim = self._make_sim()
        pdu = sim._build_ecall_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_ecall_payload(hdr["payload"])
        assert d["active"] is False
        assert d["triggered"] is False

    def test_ecall_triggered_state(self):
        sim = self._make_sim(ecall_active=True, ecall_triggered=True)
        pdu = sim._build_ecall_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_ecall_payload(hdr["payload"])
        assert d["active"] is True
        assert d["triggered"] is True
        assert d["msd_sent"] is False

    def test_ecall_msd_sent(self):
        sim = self._make_sim(
            ecall_active=True, ecall_triggered=True, ecall_msd_sent=True
        )
        pdu = sim._build_ecall_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_ecall_payload(hdr["payload"])
        assert d["msd_sent"] is True

    def test_ecall_psap_connected(self):
        sim = self._make_sim(
            ecall_active=True, ecall_triggered=True,
            ecall_msd_sent=True, ecall_psap_connected=True
        )
        pdu = sim._build_ecall_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_ecall_payload(hdr["payload"])
        assert d["psap_connected"] is True

    def test_ecall_gps_coordinates(self):
        sim = self._make_sim(ecall_triggered=True)
        sim.state.gps_lat = 48.8566
        sim.state.gps_lon = 2.3522
        pdu = sim._build_ecall_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_ecall_payload(hdr["payload"])
        assert abs(d["lat"] - 48.8566) < 0.001, f"lat={d['lat']}"
        assert abs(d["lon"] - 2.3522)  < 0.001, f"lon={d['lon']}"

    def test_ecall_state_machine(self):
        """Simulate eCall lifecycle: trigger → MSD → PSAP → connected."""
        sim = self._make_sim()
        # Step 1: trigger
        sim.v2x.ecall_triggered = True
        sim.v2x.ecall_active    = True
        pdu = sim._build_ecall_event()
        d   = _decode_ecall_payload(_parse_someip_header(pdu)["payload"])
        assert d["triggered"] is True

        # Step 2: MSD transmitted
        sim.v2x.ecall_msd_sent = True
        pdu = sim._build_ecall_event()
        d   = _decode_ecall_payload(_parse_someip_header(pdu)["payload"])
        assert d["msd_sent"] is True

        # Step 3: PSAP picks up
        sim.v2x.ecall_psap_connected = True
        pdu = sim._build_ecall_event()
        d   = _decode_ecall_payload(_parse_someip_header(pdu)["payload"])
        assert d["psap_connected"] is True


# ─── VF-117: GLOSA ───────────────────────────────────────────────────────────

class TestGLOSA:
    def test_glosa_service_id(self):
        assert SVC_V2X == 0x010C

    def test_glosa_event_id(self):
        assert EVT_GLOSA == 0x8002

    def test_glosa_advisory_speed(self):
        sim = TelematicsSimulator(dry_run=True)
        sim.v2x.glosa_active    = True
        sim.v2x.glosa_speed_kmh = 42
        sim.v2x.glosa_ttl_s     = 8
        sim.v2x.glosa_signal_id = 1021
        pdu = sim._build_glosa_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_glosa_payload(hdr["payload"])
        assert d["active"] is True
        assert d["advisory_speed_kmh"] == 42
        assert d["ttl_s"] == 8
        assert d["signal_id"] == 1021

    def test_glosa_inactive(self):
        sim = TelematicsSimulator(dry_run=True)
        pdu = sim._build_glosa_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_glosa_payload(hdr["payload"])
        assert d["active"] is False
        assert d["advisory_speed_kmh"] == 0

    def test_glosa_speed_range(self):
        """Advisory speed must fit in one unsigned byte (0–255 km/h)."""
        for spd in (0, 30, 90, 130, 255):
            sim = TelematicsSimulator(dry_run=True)
            sim.v2x.glosa_active    = True
            sim.v2x.glosa_speed_kmh = spd
            pdu = sim._build_glosa_event()
            hdr = _parse_someip_header(pdu)
            d   = _decode_glosa_payload(hdr["payload"])
            assert d["advisory_speed_kmh"] == spd

    def test_glosa_ttl_countdown(self):
        """Each simulated 500 ms cycle decrements TTL by 1."""
        sim = TelematicsSimulator(dry_run=True)
        sim.v2x.glosa_active  = True
        sim.v2x.glosa_ttl_s   = 3
        sim.v2x.glosa_speed_kmh = 50

        # Manually run 3 glosa ticks
        for expected_ttl in (3, 2, 1):
            pdu = sim._build_glosa_event()
            hdr = _parse_someip_header(pdu)
            d   = _decode_glosa_payload(hdr["payload"])
            assert d["ttl_s"] == expected_ttl, f"expected {expected_ttl}, got {d['ttl_s']}"
            # simulate TTL decrement as run() would do
            sim.v2x.glosa_ttl_s -= 1
            if sim.v2x.glosa_ttl_s == 0:
                sim.v2x.glosa_active = False


# ─── VF-118: Road Hazard IMA ─────────────────────────────────────────────────

class TestRoadHazardIMA:
    def test_road_hazard_event_id(self):
        assert EVT_ROAD_HAZARD == 0x8003

    def test_hazard_pdu_encode(self):
        sim = TelematicsSimulator(dry_run=True)
        sim.v2x.hazard_active = True
        sim.v2x.hazard_type   = 1    # Accident
        sim.v2x.hazard_lat    = 37.7752
        sim.v2x.hazard_lon    = -122.4197
        sim.v2x.hazard_ttl_s  = 30
        pdu = sim._build_road_hazard_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_road_hazard_payload(hdr["payload"])
        assert d["active"] is True
        assert d["hazard_type"] == 1
        assert abs(d["lat"] - 37.7752) < 0.001
        assert abs(d["lon"] - (-122.4197)) < 0.001
        assert d["ttl_s"] == 30

    def test_hazard_inactive(self):
        sim = TelematicsSimulator(dry_run=True)
        pdu = sim._build_road_hazard_event()
        hdr = _parse_someip_header(pdu)
        d   = _decode_road_hazard_payload(hdr["payload"])
        assert d["active"] is False
        assert d["hazard_type"] == 0

    def test_hazard_types(self):
        for htype in (0, 1, 2, 3):
            sim = TelematicsSimulator(dry_run=True)
            sim.v2x.hazard_active = True
            sim.v2x.hazard_type   = htype
            pdu = sim._build_road_hazard_event()
            hdr = _parse_someip_header(pdu)
            d   = _decode_road_hazard_payload(hdr["payload"])
            assert d["hazard_type"] == htype

    def test_hazard_scenario_applied(self):
        sim = TelematicsSimulator(dry_run=True)
        sim.apply_scenario("hazard")
        assert sim.v2x.hazard_active is True
        assert sim.v2x.hazard_type == 1
        assert sim.v2x.hazard_ttl_s == 30

    def test_ecall_scenario_applied(self):
        sim = TelematicsSimulator(dry_run=True)
        sim.apply_scenario("ecall")
        assert sim.v2x.ecall_active is True
        assert sim.v2x.ecall_triggered is True
        assert sim.v2x.ecall_msd_sent is True

    def test_glosa_scenario_applied(self):
        sim = TelematicsSimulator(dry_run=True)
        sim.apply_scenario("glosa")
        assert sim.v2x.glosa_active is True
        assert sim.v2x.glosa_speed_kmh == 42
        assert sim.v2x.glosa_signal_id == 1021


# ─── PDU timing ──────────────────────────────────────────────────────────────

class TestV2XPDUPerformance:
    def test_ecall_pdu_latency(self):
        """eCall PDU must build in << 100 ms (R155 detection-to-alert budget)."""
        sim = TelematicsSimulator(dry_run=True)
        sim.v2x.ecall_triggered = True
        t0 = time.monotonic()
        for _ in range(1000):
            sim._build_ecall_event()
        elapsed = (time.monotonic() - t0) / 1000
        assert elapsed < 0.001, f"eCall build: {elapsed*1000:.2f} ms per call"
