"""J1939 PGN/SPN decode: ID parsing, SPN extraction, REST endpoint."""
import pytest
from opensdv.core.j1939 import is_29bit, parse_29bit_id, decode_pgn, pgn_table_list, PGN_TABLE


# ---- is_29bit ---------------------------------------------------------------

def test_is_29bit_true():
    # EFF bit (bit 31) set
    assert is_29bit(0x80000000 | 0x18FF00FE) is True


def test_is_29bit_false():
    assert is_29bit(0x123) is False


# ---- parse_29bit_id: PDU2 (broadcast, PF >= 240) ----------------------------

def test_parse_pdu2_eec1():
    # EEC1: priority=3, DP=0, PF=0xF0, PS=0x04, SA=0x00
    # raw 29-bit = priority<<26 | PF<<16 | PS<<8 | SA
    raw = (3 << 26) | (0xF0 << 16) | (0x04 << 8) | 0x00
    can_id = 0x80000000 | raw
    r = parse_29bit_id(can_id)
    assert r["pgn"] == 0xF004
    assert r["sa"] == 0x00
    assert r["da"] is None          # PDU2 — broadcast
    assert r["priority"] == 3


def test_parse_pdu1_addressed():
    # PDU1: PF=0xEC (236 < 240), PS=destination=0x55, SA=0x20
    raw = (6 << 26) | (0xEC << 16) | (0x55 << 8) | 0x20
    can_id = 0x80000000 | raw
    r = parse_29bit_id(can_id)
    assert r["pgn"] == 0xEC00        # PS stripped to 0 in PGN for PDU1
    assert r["sa"] == 0x20
    assert r["da"] == 0x55
    assert r["priority"] == 6


# ---- decode_pgn: EEC1 (engine speed) ----------------------------------------

def test_decode_pgn_engine_speed():
    # EEC1 PGN=0xF004; EngineSpeed SPN 190: start_bit=24, length=16, factor=0.125
    # place 2000 rpm: raw = 2000 / 0.125 = 16000 = 0x3E80
    data = bytearray(8)
    raw_val = int(2000 / 0.125)          # 16000
    data[3] = raw_val & 0xFF
    data[4] = (raw_val >> 8) & 0xFF
    result = decode_pgn(0xF004, bytes(data))
    assert abs(result["EngineSpeed"] - 2000.0) < 0.2


def test_decode_pgn_coolant_temp():
    # ET1 PGN=0xFEEE; EngineCoolantTemp SPN 110: start_bit=0, length=8, factor=1, offset=-40
    # 85 °C: raw = 85 + 40 = 125
    data = bytearray(8)
    data[0] = 125
    result = decode_pgn(0xFEEE, bytes(data))
    assert result["EngineCoolantTemp"] == pytest.approx(85.0)


def test_decode_pgn_unknown_returns_empty():
    assert decode_pgn(0x9999, b"\x00" * 8) == {}


def test_decode_pgn_short_data_skips_oversized_spns():
    # ET1 has EngineOilTemp at start_bit=32 (bytes 4-5); skip it when data is only 4 bytes
    data = bytearray(4)
    data[0] = 125  # coolant temp raw = 125 → 85°C
    result = decode_pgn(0xFEEE, bytes(data))
    assert "EngineCoolantTemp" in result
    assert "EngineOilTemp" not in result  # sits in bytes 4-5, beyond our 4-byte payload


# ---- pgn_table_list ---------------------------------------------------------

def test_pgn_table_list_structure():
    rows = pgn_table_list()
    assert len(rows) == len(PGN_TABLE)
    for row in rows:
        assert "pgn" in row and "pgn_hex" in row and "name" in row and "spns" in row
        assert row["pgn_hex"].startswith("0x")


# ---- REST endpoint ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_j1939_pgns_endpoint(client):
    r = client.get("/api/v1/can/j1939/pgns")
    assert r.status_code == 200
    data = r.get_json()
    assert "pgns" in data
    assert any(p["name"] == "EEC1" for p in data["pgns"])
