"""
test_qnx_diag_extended.py — live tests of the extended UDS diagnostics of the QNX ECU (SW-DIAG-001..005).

Each test opens its own DoIP connection (a new connection starts in the default session with SecurityAccess
locked), so no test depends on the session state another one left behind.

Requires the QNX ECU in QEMU (see test_qnx_ecu.py); skipped when it is not reachable.
"""
import socket
import struct
import time

import pytest

from test_qnx_ecu import (DOIP_HOST, DOIP_PORT, TESTER_ADDR, DOIP_PT_ROUTING_REQ, _doip_frame,
                          _recv_all_frames, _security_unlock, _uds_send, skip_no_qnx)

pytestmark = skip_no_qnx

NRC_SUBFN, NRC_IMLOIF, NRC_COND, NRC_SEC_DENIED, NRC_NOT_IN_SESSION = 0x12, 0x13, 0x22, 0x33, 0x7F


@pytest.fixture
def ecu():
    s = socket.create_connection((DOIP_HOST, DOIP_PORT), timeout=5)
    s.sendall(_doip_frame(DOIP_PT_ROUTING_REQ, struct.pack(">HBxxxx", TESTER_ADDR, 0x00)))
    _recv_all_frames(s, timeout=1.0)
    yield s
    s.close()


def _nrc(resp, sid):
    assert len(resp) == 3 and resp[0] == 0x7F and resp[1] == sid, f"expected NRC for 0x{sid:02X}, got {resp.hex()}"
    return resp[2]


def _extended(s):
    r = _uds_send(s, bytes([0x10, 0x03]))
    assert r and r[0] == 0x50
    return s


# ── SW-DIAG-001: ReadDID 0x0200 / 0x0202 / 0x0203 in the extended session ───────────────────────────────
class TestReadDids:
    def test_sw_diag_001_default_session_refuses_the_calibration_dids(self, ecu):
        for did in (0x0200, 0x0202, 0x0203):
            assert _nrc(_uds_send(ecu, bytes([0x22, did >> 8, did & 0xFF])), 0x22) == NRC_NOT_IN_SESSION

    def test_sw_diag_001_lane_calib_is_one_signed_byte(self, ecu):
        r = _uds_send(_extended(ecu), bytes([0x22, 0x02, 0x00]))
        assert r[:3] == bytes([0x62, 0x02, 0x00]) and len(r) == 4

    def test_sw_diag_001_odometer_is_uint24_and_grows_with_speed(self, ecu):
        _extended(ecu)
        a = _uds_send(ecu, bytes([0x22, 0x02, 0x02]))
        assert a[:3] == bytes([0x62, 0x02, 0x02]) and len(a) == 6
        odo_a = int.from_bytes(a[3:6], "big")
        assert 12345 <= odo_a < 2 ** 24
        time.sleep(1.5)
        odo_b = int.from_bytes(_uds_send(ecu, bytes([0x22, 0x02, 0x02]))[3:6], "big")
        assert odo_b >= odo_a, "the odometer must never decrease"

    def test_sw_diag_001_trip_reset_flag_is_one_byte(self, ecu):
        r = _uds_send(_extended(ecu), bytes([0x22, 0x02, 0x03]))
        assert r[:3] == bytes([0x62, 0x02, 0x03]) and len(r) == 4 and r[3] in (0, 1)


# ── SW-DIAG-002: WriteDID 0x0201 / 0x0204 need SecurityAccess ───────────────────────────────────────────
class TestWriteDids:
    @pytest.mark.parametrize("did", [0x0201, 0x0204])
    def test_sw_diag_002_write_without_unlock_is_refused_with_0x33(self, ecu, did):
        _extended(ecu)
        assert _nrc(_uds_send(ecu, bytes([0x2E, did >> 8, did & 0xFF, 0x05])), 0x2E) == NRC_SEC_DENIED

    @pytest.mark.parametrize("did,read_did", [(0x0201, 0x0201), (0x0204, 0x0200)])
    @pytest.mark.parametrize("value", [0x05, 0xFB])  # +5 and -5 as sint8
    def test_sw_diag_002_write_after_unlock_is_stored(self, ecu, did, read_did, value):
        _extended(ecu)
        assert _security_unlock(ecu)
        r = _uds_send(ecu, bytes([0x2E, did >> 8, did & 0xFF, value]))
        assert r == bytes([0x6E, did >> 8, did & 0xFF])
        back = _uds_send(ecu, bytes([0x22, read_did >> 8, read_did & 0xFF]))
        assert back[3] == value, "the value written must be the value read back"

    def test_sw_diag_002_short_write_is_rejected(self, ecu):
        _extended(ecu)
        assert _security_unlock(ecu)
        assert _nrc(_uds_send(ecu, bytes([0x2E, 0x02, 0x01])), 0x2E) == NRC_IMLOIF


# ── SW-DIAG-003: RoutineControl 0x0101 / 0x0102 / 0x0103 need the extended session ─────────────────────
class TestRoutines:
    @pytest.mark.parametrize("rid", [0x0101, 0x0102, 0x0103])
    def test_sw_diag_003_default_session_refuses_with_0x22(self, ecu, rid):
        assert _nrc(_uds_send(ecu, bytes([0x31, 0x01, rid >> 8, rid & 0xFF])), 0x31) == NRC_COND

    @pytest.mark.parametrize("rid", [0x0101, 0x0102, 0x0103])
    def test_sw_diag_003_extended_session_starts_the_routine(self, ecu, rid):
        r = _uds_send(_extended(ecu), bytes([0x31, 0x01, rid >> 8, rid & 0xFF]))
        assert r[:4] == bytes([0x71, 0x01, rid >> 8, rid & 0xFF]) and r[4] == 0x00

    def test_sw_diag_003_routines_change_the_data_they_name(self, ecu):
        _extended(ecu)
        _uds_send(ecu, bytes([0x31, 0x01, 0x01, 0x01]))
        assert _uds_send(ecu, bytes([0x22, 0x02, 0x01]))[3] == 0xFD          # CompassCalAuto -> -3
        _uds_send(ecu, bytes([0x31, 0x01, 0x01, 0x02]))
        assert _uds_send(ecu, bytes([0x22, 0x02, 0x00]))[3] == 0x04          # LaneOffsetCal -> +4
        _uds_send(ecu, bytes([0x31, 0x01, 0x01, 0x03]))
        assert _uds_send(ecu, bytes([0x22, 0x02, 0x03]))[3] == 0x01          # TripReset -> flag set

    def test_sw_diag_003_only_start_is_supported(self, ecu):
        assert _nrc(_uds_send(_extended(ecu), bytes([0x31, 0x02, 0x01, 0x03])), 0x31) == NRC_SUBFN


# ── SW-DIAG-004: SecurityAccess level 1 ─────────────────────────────────────────────────────────────────
class TestSecurityAccess:
    def test_sw_diag_004_seed_is_refused_in_the_default_session(self, ecu):
        assert _nrc(_uds_send(ecu, bytes([0x27, 0x01])), 0x27) == NRC_COND

    def test_sw_diag_004_correct_key_unlocks(self, ecu):
        assert _security_unlock(_extended(ecu))

    def test_sw_diag_004_wrong_key_is_refused_with_0x35(self, ecu):
        _extended(ecu)
        seed = struct.unpack(">I", _uds_send(ecu, bytes([0x27, 0x01]))[2:6])[0]
        bad = _uds_send(ecu, bytes([0x27, 0x02]) + struct.pack(">I", (seed ^ 0xA5A5A5A5) ^ 1))
        assert _nrc(bad, 0x27) == 0x35
        assert _nrc(_uds_send(ecu, bytes([0x2E, 0x02, 0x01, 0x01])), 0x2E) == NRC_SEC_DENIED, "still locked"

    def test_sw_diag_004_unlock_is_lost_when_returning_to_the_default_session(self, ecu):
        _extended(ecu)
        assert _security_unlock(ecu)
        _uds_send(ecu, bytes([0x10, 0x01]))
        _extended(ecu)
        assert _nrc(_uds_send(ecu, bytes([0x2E, 0x02, 0x01, 0x01])), 0x2E) == NRC_SEC_DENIED


# ── SW-DIAG-005: session transitions and the 5 s timeout ────────────────────────────────────────────────
class TestSessions:
    def test_sw_diag_005_default_to_extended(self, ecu):
        assert _uds_send(ecu, bytes([0x10, 0x03]))[:2] == bytes([0x50, 0x03])

    def test_sw_diag_005_programming_only_from_extended(self, ecu):
        assert _nrc(_uds_send(ecu, bytes([0x10, 0x02])), 0x10) == NRC_COND
        _extended(ecu)
        assert _uds_send(ecu, bytes([0x10, 0x02]))[:2] == bytes([0x50, 0x02])

    def test_sw_diag_005_unknown_session_is_refused(self, ecu):
        assert _nrc(_uds_send(ecu, bytes([0x10, 0x7F])), 0x10) == NRC_SUBFN

    def test_sw_diag_005_extended_session_times_out_after_5_seconds(self, ecu):
        _extended(ecu)
        assert _security_unlock(ecu)
        time.sleep(5.6)
        # the session fell back to default: calibration DIDs are refused again and security is locked
        assert _nrc(_uds_send(ecu, bytes([0x22, 0x02, 0x00])), 0x22) == NRC_NOT_IN_SESSION
        assert _nrc(_uds_send(ecu, bytes([0x2E, 0x02, 0x01, 0x01])), 0x2E) == NRC_SEC_DENIED

    def test_sw_diag_005_tester_present_keeps_the_session_alive(self, ecu):
        _extended(ecu)
        for _ in range(4):
            time.sleep(1.8)
            assert _uds_send(ecu, bytes([0x3E, 0x00]))[:1] == b"\x7E"
        assert _uds_send(ecu, bytes([0x22, 0x02, 0x00]))[0] == 0x62, "7.2 s total, still extended"
