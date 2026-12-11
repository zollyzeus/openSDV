"""Rounds 1131-1140: Coverage unknown count, ARXML frame detail, ODX DTC detail,
DBC sender list, scripts error count, FIBEX frame detail, recording session names,
channel recording state, job output, alert stale threshold."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1131: Coverage latest unknown count condensed summary ───────────────

def test_can_coverage_latest_unknown_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/unknown/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_unknown_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/unknown/count/summary")
    data = r.get_json()
    assert "count" in data
    assert isinstance(data["count"], int)


# ── Round 1132: ARXML frame detail condensed summary ─────────────────────────

def test_can_arxml_frame_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1132/frame/MyFrame/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1133: ODX DTC detail condensed summary ─────────────────────────────

def test_can_odx_dtc_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1133/dtc/P0100/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1134: DBC messages sender list condensed summary ───────────────────

def test_can_dbc_sender_list_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1134/messages/sender/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1135: Script runs error count condensed summary ─────────────────────

def test_can_scripts_runs_errors_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/errors/count/summary")
    assert r.status_code == 200


def test_can_scripts_runs_errors_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/errors/count/summary")
    data = r.get_json()
    assert "error_count" in data
    assert "total_runs" in data
    assert isinstance(data["error_count"], int)


# ── Round 1136: FIBEX frame detail condensed summary ─────────────────────────

def test_can_fibex_frame_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1136/frame/MyFrame/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1137: Recording session names list condensed summary ────────────────

def test_can_recording_sessions_name_list_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/name/list/summary")
    assert r.status_code == 200


def test_can_recording_sessions_name_list_shape(client):
    r = client.get("/api/v1/can/recording/sessions/name/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "names" in data
    assert isinstance(data["names"], list)


# ── Round 1138: Channel recording state condensed summary ────────────────────

def test_can_channel_recording_state_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_1138/recording/state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1139: Job output condensed summary ─────────────────────────────────

def test_can_jobs_output_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1139/output/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1140: Alert rule stale threshold condensed summary ──────────────────

def test_can_alerts_stale_unknown(client):
    r = client.get("/api/v1/can/alerts/no_such_1140/stale/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
