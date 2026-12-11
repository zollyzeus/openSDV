"""Rounds 1141-1150: LIN speed, DBC message DLC, coverage timestamp,
gateway transform, NM running, script last-run status, ODX comparams,
FIBEX LIN frames list, ARXML sender names, coverage history run_id."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1141: LDF speed condensed summary ───────────────────────────────────

def test_can_lin_speed_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1141/speed/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1142: DBC message DLC condensed summary ─────────────────────────────

def test_can_dbc_message_dlc_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1142/message/100/dlc/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1143: Coverage latest timestamp condensed summary ───────────────────

def test_can_coverage_latest_timestamp_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/timestamp/summary")
    assert r.status_code == 200


def test_can_coverage_latest_timestamp_shape(client):
    r = client.get("/api/v1/can/coverage/latest/timestamp/summary")
    data = r.get_json()
    assert "timestamp" in data
    assert "run_id" in data


# ── Round 1144: Gateway transform condensed summary ───────────────────────────

def test_can_gateway_transform_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1144/transform/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1145: NM session running state condensed summary ────────────────────

def test_can_nm_running_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1145/running/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1146: Script last-run status condensed summary ─────────────────────

def test_can_script_last_run_status_unknown(client):
    r = client.get("/api/v1/can/scripts/no_such_1146/last-run/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1147: ODX comparams count condensed summary ────────────────────────

def test_can_odx_comparams_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1147/comparams/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1148: FIBEX LIN frames list condensed summary ──────────────────────

def test_can_fibex_lin_frames_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1148/lin-frames/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1149: ARXML sender names condensed summary ─────────────────────────

def test_can_arxml_senders_names_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1149/senders/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1150: Coverage history latest run_id condensed summary ──────────────

def test_can_coverage_history_latest_run_id_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/latest/run_id/summary")
    assert r.status_code == 200


def test_can_coverage_history_latest_run_id_shape(client):
    r = client.get("/api/v1/can/coverage/history/latest/run_id/summary")
    data = r.get_json()
    assert "run_id" in data
    assert "timestamp" in data
