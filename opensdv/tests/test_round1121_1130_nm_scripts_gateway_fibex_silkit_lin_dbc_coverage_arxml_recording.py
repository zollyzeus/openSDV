"""Rounds 1121-1130: NM channel, script output, gateway map, FIBEX ECU rx,
SIL Kit state, LIN protocol, DBC max-id, coverage requirements count,
ARXML sender list, recording tags count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1121: NM session channel condensed summary ─────────────────────────

def test_can_nm_channel_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1121/channel/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1122: Script output condensed summary ───────────────────────────────

def test_can_script_output_unknown(client):
    r = client.get("/api/v1/can/scripts/no_such_1122/output/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1123: Gateway rule map condensed summary ────────────────────────────

def test_can_gateway_map_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1123/map/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1124: FIBEX ECU rx count condensed summary ─────────────────────────

def test_can_fibex_ecu_rx_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1124/ecu/ECU1/rx/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1125: SIL Kit bridge state condensed summary ───────────────────────

def test_can_silkit_state_unknown(client):
    r = client.get("/api/v1/can/silkit/no_such_1125/state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1126: LIN protocol condensed summary ───────────────────────────────

def test_can_lin_protocol_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1126/protocol/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1127: DBC messages max-ID condensed summary ────────────────────────

def test_can_dbc_max_id_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1127/messages/max-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1128: Coverage latest requirements count condensed summary ──────────

def test_can_coverage_latest_req_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_req_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/count/summary")
    data = r.get_json()
    assert "count" in data
    assert isinstance(data["count"], int)


# ── Round 1129: ARXML frames unique senders condensed summary ─────────────────

def test_can_arxml_sender_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1129/frames/sender/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1130: Recording session tags count condensed summary ────────────────

def test_can_recording_tags_count_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1130/tags/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
