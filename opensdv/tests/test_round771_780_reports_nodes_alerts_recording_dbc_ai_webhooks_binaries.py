"""Rounds 771-780: metrics/sessions reports, node RX specs list, active alerts list,
recording frames/checkpoints count, DBC filter, AI history count,
webhook deliveries count, binary summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_771", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 771: Metrics report condensed summary ───────────────────────────────

def test_report_metrics_returns_200(client):
    r = client.get("/api/v1/can/report/metrics/summary")
    assert r.status_code == 200


def test_report_metrics_shape(client):
    r = client.get("/api/v1/can/report/metrics/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "signal_count" in data
    assert "alert_rule_count" in data
    assert "active_alert_count" in data
    assert isinstance(data["channel_count"], int)


# ── Round 772: Report sessions count condensed summary ───────────────────────

def test_report_sessions_count_returns_200(client):
    r = client.get("/api/v1/can/report/sessions/count/summary")
    assert r.status_code == 200


def test_report_sessions_count_shape(client):
    r = client.get("/api/v1/can/report/sessions/count/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "active" in data
    assert isinstance(data["session_count"], int)


# ── Round 773: Node RX spec list condensed summary ───────────────────────────

def test_node_rx_specs_list_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_773/rx-specs/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_rx_specs_list_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/rx-specs/list/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "rx_spec_count" in data
    assert "rx_specs" in data
    assert isinstance(data["rx_specs"], list)


# ── Round 774: Active alerts list condensed summary ──────────────────────────

def test_alerts_active_list_returns_200(client):
    r = client.get("/api/v1/can/alerts/active/list/summary")
    assert r.status_code == 200


def test_alerts_active_list_shape(client):
    r = client.get("/api/v1/can/alerts/active/list/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "alert_ids" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["alert_ids"], list)
    assert data["active_count"] == len(data["alert_ids"])


# ── Round 775: Recording session frame count condensed summary ────────────────

def test_recording_session_frames_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_775/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_frames_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/frames/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "frame_count" in data
    assert isinstance(data["frame_count"], int)
    assert data["frame_count"] >= 0


# ── Round 776: DBC filter state condensed summary ────────────────────────────

def test_dbc_filter_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_776/filter/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 777: AI-generated test history count condensed summary ──────────────

def test_ai_history_count_returns_200(client):
    r = client.get("/api/v1/ai/generate-test/history/count/summary")
    assert r.status_code == 200


def test_ai_history_count_shape(client):
    r = client.get("/api/v1/ai/generate-test/history/count/summary")
    data = r.get_json()
    assert "generated_count" in data
    assert isinstance(data["generated_count"], int)
    assert data["generated_count"] >= 0


# ── Round 778: Webhook deliveries count condensed summary ────────────────────

def test_webhook_deliveries_count_unknown(client):
    r = client.get("/api/v1/can/webhooks/no_such_778/deliveries/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 779: Recording session checkpoints count condensed summary ──────────

def test_recording_session_checkpoints_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_779/checkpoints/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_checkpoints_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/checkpoints/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "checkpoint_count" in data
    assert isinstance(data["checkpoint_count"], int)


# ── Round 780: Binary file metadata condensed summary ────────────────────────

def test_binary_summary_unknown(client):
    r = client.get("/api/v1/binaries/no_such_780/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
