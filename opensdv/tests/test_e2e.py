"""Tests for AUTOSAR E2E Profile 1 and Profile 2 — CRC, counter, fault injection."""
import pytest
from opensdv.core.e2e import (
    crc8_j1850, crc8_autosar,
    E2EProfile1Config, E2EProfile2Config,
    E2ESenderState, E2EReceiverState,
    freeze_counter, unfreeze_counter, jump_counter, corrupt_crc,
    e2e_protect, e2e_check,
    OK, REPEATED, WRONG_SEQUENCE, WRONG_CRC, ERROR,
)


# ===========================================================================
# CRC-8 reference vectors
# ===========================================================================

def test_crc8_j1850_empty():
    # Empty data with init 0xFF → 0xFF (identity under no data)
    assert crc8_j1850(b"", 0xFF) == 0xFF


def test_crc8_j1850_known_vector():
    # CRC-8/0x1D, init=0xFF, no reflect, no final-XOR: [0x01,0x02,0x03,0x04] = 0x98
    result = crc8_j1850(bytes([0x01, 0x02, 0x03, 0x04]))
    assert result == 0x98


def test_crc8_autosar_known_vector():
    # CRC-8/0x2F, init=0xFF, no reflect, final-XOR 0xFF: [0x01,0x02,0x03,0x04] = 0x13
    result = crc8_autosar(bytes([0x01, 0x02, 0x03, 0x04]))
    assert result == 0x13


def test_crc8_j1850_single_byte():
    # Single 0xFF byte with init 0xFF
    result = crc8_j1850(bytes([0xFF]))
    assert isinstance(result, int)
    assert 0 <= result <= 255


def test_crc8_different_poly():
    # J1850 and AUTOSAR must give different results for the same input
    data = bytes([0xDE, 0xAD, 0xBE, 0xEF])
    assert crc8_j1850(data) != crc8_autosar(data)


# ===========================================================================
# Profile 1 — basic protect / check
# ===========================================================================

def _p1(data_id=0x1234, max_delta=15):
    return E2EProfile1Config(data_id=data_id, max_delta=max_delta)


def test_p1_protect_length():
    cfg = _p1()
    pdu = cfg.protect(b"\xAA\xBB\xCC\xDD", E2ESenderState())
    assert len(pdu) == 3 + 4  # 3-byte header + 4-byte payload


def test_p1_protect_header_length_field():
    cfg = _p1()
    pdu = cfg.protect(b"\xAA\xBB\xCC\xDD", E2ESenderState())
    assert pdu[1] == 7  # length = 3 + 4


def test_p1_check_ok():
    cfg = _p1()
    state = E2ESenderState()
    pdu = cfg.protect(b"\x01\x02\x03\x04", state)
    rstate = E2EReceiverState()
    assert cfg.check(pdu, rstate) == OK


def test_p1_check_two_frames_ok():
    cfg = _p1()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    pdu1 = cfg.protect(b"\x01\x02", sstate)
    pdu2 = cfg.protect(b"\x03\x04", sstate)
    assert cfg.check(pdu1, rstate) == OK
    assert cfg.check(pdu2, rstate) == OK


def test_p1_counter_increments():
    cfg = _p1()
    sstate = E2ESenderState()
    pdu1 = cfg.protect(b"\x00", sstate)
    pdu2 = cfg.protect(b"\x00", sstate)
    c1 = (pdu1[0] >> 4) & 0x0F
    c2 = (pdu2[0] >> 4) & 0x0F
    assert c2 == (c1 + 1) & 0x0F


def test_p1_counter_wraps_at_15():
    cfg = _p1()
    sstate = E2ESenderState(counter=14)
    pdu1 = cfg.protect(b"\x00", sstate)  # counter=14, advances to 15
    pdu2 = cfg.protect(b"\x00", sstate)  # counter=15, advances to 0
    c1 = (pdu1[0] >> 4) & 0x0F
    c2 = (pdu2[0] >> 4) & 0x0F
    assert c1 == 14
    assert c2 == 15
    pdu3 = cfg.protect(b"\x00", sstate)  # counter=0 (wrapped)
    c3 = (pdu3[0] >> 4) & 0x0F
    assert c3 == 0


def test_p1_data_id_nibble_in_header():
    cfg = E2EProfile1Config(data_id=0xAB12)
    sstate = E2ESenderState()
    pdu = cfg.protect(b"\x00", sstate)
    # data_id_nibble = (0xAB >> 0) & 0x0F = nibble of high byte of data_id
    # = (0xAB >> 8) & 0x0F — wait: data_id=0xAB12, high byte = 0xAB
    # data_id_nibble = 0xAB & 0x0F = 0x0B
    data_id_nibble = (cfg.data_id >> 8) & 0x0F  # 0x0B
    assert (pdu[0] & 0x0F) == data_id_nibble


def test_p1_wrong_crc_detected():
    cfg = _p1()
    sstate = E2ESenderState()
    pdu = bytearray(cfg.protect(b"\x01\x02\x03\x04", sstate))
    pdu[2] ^= 0xFF   # corrupt CRC byte
    rstate = E2EReceiverState()
    assert cfg.check(bytes(pdu), rstate) == WRONG_CRC


def test_p1_too_short_is_error():
    cfg = _p1()
    rstate = E2EReceiverState()
    assert cfg.check(b"\x00\x00", rstate) == ERROR


def test_p1_wrong_length_is_error():
    cfg = _p1()
    sstate = E2ESenderState()
    pdu = bytearray(cfg.protect(b"\x01\x02", sstate))
    pdu[1] = pdu[1] + 5   # lie about length
    rstate = E2EReceiverState()
    assert cfg.check(bytes(pdu), rstate) == ERROR


# ===========================================================================
# Profile 1 — counter fault injection
# ===========================================================================

def test_p1_freeze_counter_gives_repeated():
    cfg = _p1()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    pdu1 = cfg.protect(b"\x00", sstate)
    cfg.check(pdu1, rstate)              # OK, last_counter = 0

    freeze_counter(sstate)
    pdu2 = cfg.protect(b"\x00", sstate)  # counter stays at 1 (sent 0 again)
    pdu3 = cfg.protect(b"\x00", sstate)  # counter still frozen
    assert cfg.check(pdu2, rstate) == OK        # first time: 1 → OK
    assert cfg.check(pdu3, rstate) == REPEATED  # same counter again


def test_p1_jump_counter_gives_wrong_sequence():
    cfg = E2EProfile1Config(data_id=0x1234, max_delta=3)
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    pdu1 = cfg.protect(b"\x00", sstate)
    cfg.check(pdu1, rstate)   # OK

    jump_counter(sstate, delta=5)  # > max_delta=3
    pdu2 = cfg.protect(b"\x00", sstate)
    assert cfg.check(pdu2, rstate) == WRONG_SEQUENCE


def test_p1_corrupt_crc_gives_wrong_crc():
    cfg = _p1()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    corrupt_crc(sstate)
    pdu = cfg.protect(b"\x01\x02", sstate)
    assert cfg.check(pdu, rstate) == WRONG_CRC


def test_p1_corrupt_crc_one_shot():
    cfg = _p1()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    corrupt_crc(sstate)
    cfg.protect(b"\x00", sstate)   # consumes the flag
    pdu2 = cfg.protect(b"\x00", sstate)
    assert cfg.check(pdu2, rstate) == OK


def test_p1_unfreeze_counter_resumes():
    cfg = _p1()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    pdu1 = cfg.protect(b"\x00", sstate)
    cfg.check(pdu1, rstate)
    freeze_counter(sstate)
    cfg.protect(b"\x00", sstate)
    unfreeze_counter(sstate)
    pdu3 = cfg.protect(b"\x00", sstate)
    # counter should have advanced once after unfreeze
    assert cfg.check(pdu3, rstate) == OK


# ===========================================================================
# Profile 2 — basic protect / check
# ===========================================================================

def _p2(data_id=0x5678, max_delta=15):
    return E2EProfile2Config(data_id=data_id, max_delta=max_delta)


def test_p2_protect_length():
    cfg = _p2()
    pdu = cfg.protect(b"\x01\x02\x03\x04", E2ESenderState())
    assert len(pdu) == 7


def test_p2_check_ok():
    cfg = _p2()
    sstate = E2ESenderState()
    pdu = cfg.protect(b"\xDE\xAD\xBE\xEF", sstate)
    rstate = E2EReceiverState()
    assert cfg.check(pdu, rstate) == OK


def test_p2_counter_in_low_nibble():
    cfg = _p2()
    sstate = E2ESenderState()
    pdu = cfg.protect(b"\x00", sstate)
    assert (pdu[0] >> 4) == 0x00   # high nibble reserved = 0


def test_p2_wrong_crc_detected():
    cfg = _p2()
    sstate = E2ESenderState()
    pdu = bytearray(cfg.protect(b"\xAB\xCD", sstate))
    pdu[2] ^= 0xAA
    rstate = E2EReceiverState()
    assert cfg.check(bytes(pdu), rstate) == WRONG_CRC


def test_p2_freeze_counter_repeated():
    cfg = _p2()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    pdu1 = cfg.protect(b"\x00", sstate)
    cfg.check(pdu1, rstate)
    freeze_counter(sstate)
    pdu2 = cfg.protect(b"\x00", sstate)
    pdu3 = cfg.protect(b"\x00", sstate)
    cfg.check(pdu2, rstate)                # first after freeze: OK (counter advanced once before freeze)
    assert cfg.check(pdu3, rstate) == REPEATED


def test_p2_jump_counter_wrong_sequence():
    cfg = E2EProfile2Config(data_id=0x5678, max_delta=2)
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    pdu1 = cfg.protect(b"\x00", sstate)
    cfg.check(pdu1, rstate)
    jump_counter(sstate, 4)
    pdu2 = cfg.protect(b"\x00", sstate)
    assert cfg.check(pdu2, rstate) == WRONG_SEQUENCE


def test_p2_corrupt_crc_wrong_crc():
    cfg = _p2()
    sstate = E2ESenderState()
    corrupt_crc(sstate)
    pdu = cfg.protect(b"\x00\x01", sstate)
    rstate = E2EReceiverState()
    assert cfg.check(pdu, rstate) == WRONG_CRC


# ===========================================================================
# Profile 1 vs Profile 2 — different CRC for same payload
# ===========================================================================

def test_p1_p2_different_pdus():
    payload = b"\x01\x02\x03\x04"
    pdu1 = e2e_protect(payload, data_id=0x1234, counter=0, profile=1)
    pdu2 = e2e_protect(payload, data_id=0x1234, counter=0, profile=2)
    assert pdu1[2] != pdu2[2]   # different CRC algorithms → different CRC bytes


# ===========================================================================
# Functional API (e2e_protect / e2e_check)
# ===========================================================================

def test_functional_api_roundtrip_p1():
    pdu = e2e_protect(b"\xCA\xFE\xBA\xBE", data_id=0xABCD, counter=3, profile=1)
    result = e2e_check(pdu, data_id=0xABCD, last_counter=2, profile=1)
    assert result["status"] == OK
    assert result["counter"] == 3
    assert result["payload"] == b"\xCA\xFE\xBA\xBE"


def test_functional_api_roundtrip_p2():
    pdu = e2e_protect(b"\x11\x22\x33", data_id=0x0001, counter=7, profile=2)
    result = e2e_check(pdu, data_id=0x0001, last_counter=6, profile=2)
    assert result["status"] == OK
    assert result["counter"] == 7


def test_functional_api_first_frame_no_last_counter():
    pdu = e2e_protect(b"\x00", data_id=0x1234, counter=0, profile=1)
    result = e2e_check(pdu, data_id=0x1234, last_counter=-1, profile=1)
    assert result["status"] == OK


# ===========================================================================
# Receiver state tracking
# ===========================================================================

def test_receiver_state_counts_ok():
    cfg = _p1()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    for _ in range(5):
        pdu = cfg.protect(b"\x00", sstate)
        cfg.check(pdu, rstate)
    assert rstate.ok_count == 5
    assert rstate.error_count == 0


def test_receiver_state_counts_errors():
    cfg = _p1()
    sstate = E2ESenderState()
    rstate = E2EReceiverState()
    pdu = cfg.protect(b"\x00", sstate)
    bad = bytearray(pdu)
    bad[2] ^= 0xFF
    cfg.check(bytes(bad), rstate)
    assert rstate.error_count == 1
    assert rstate.last_status == WRONG_CRC
