"""Rounds 971-980: Script runs count, ODX DTCs count, FIBEX signals count,
LDF nodes count, ARXML clusters count, channel utilization,
trace messages count, stimulus frames count, recording duration,
gateway active rules count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 971: Script runs count condensed summary ───────────────────────────

def test_can_script_runs_count_unknown(client):
    r = client.get("/api/v1/can/scripts/no_such_971/runs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 972: ODX DTCs count condensed summary ──────────────────────────────

def test_can_odx_dtcs_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_972/dtcs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 973: FIBEX signals count condensed summary ─────────────────────────

def test_can_fibex_signals_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_973/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 974: LDF nodes count condensed summary ─────────────────────────────

def test_can_lin_nodes_count_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_974/nodes/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 975: ARXML clusters count condensed summary ────────────────────────

def test_can_arxml_clusters_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_975/clusters/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 976: Channel utilization condensed summary ─────────────────────────

def test_channel_utilization_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_976/utilization/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 977: Trace messages count condensed summary ────────────────────────

def test_can_trace_messages_count_returns_200(client):
    r = client.get("/api/v1/can/trace/messages/count/summary")
    assert r.status_code == 200


def test_can_trace_messages_count_shape(client):
    r = client.get("/api/v1/can/trace/messages/count/summary")
    data = r.get_json()
    assert "message_count" in data
    assert isinstance(data["message_count"], int)
    assert data["message_count"] >= 0


# ── Round 978: Stimulus job frames sent condensed summary ────────────────────

def test_can_stimulus_frames_count_unknown(client):
    r = client.get("/api/v1/can/stimuli/no_such_978/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 979: Recording session duration condensed summary ──────────────────

def test_can_recording_duration_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_979/duration/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 980: Gateway active rules count condensed summary ──────────────────

def test_can_gateway_rules_active_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/active/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_active_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/active/count/summary")
    data = r.get_json()
    assert "total_rules" in data
    assert "active_count" in data
    assert isinstance(data["total_rules"], int)
    assert isinstance(data["active_count"], int)
