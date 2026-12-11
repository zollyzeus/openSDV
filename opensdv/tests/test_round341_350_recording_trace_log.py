"""Rounds 341-350: recording/trace/log summaries, condition/edge/NM get, channel/nodes/alerts summaries."""
import io
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def recording_session_id(client):
    """Create a recording session and return its id."""
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "test_session_341"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def condition_id(client):
    """Create a signal condition and return its id."""
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "Speed", "op": "gt", "threshold": 100.0, "label": "Fast"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def edge_rule_id(client):
    """Create an edge detector rule and return its id."""
    r = client.post("/api/v1/can/signals/edges",
                    json={"signal": "Speed", "threshold": 50.0, "direction": "rising"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def alert_rule_id(client):
    """Create an alert rule and return its id."""
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "Speed", "max": 200.0, "label": "SpeedHigh"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 341: Recording summary ──────────────────────────────────────────────

def test_recording_summary_returns_200(client):
    r = client.get("/api/v1/can/recording/summary")
    assert r.status_code == 200


def test_recording_summary_shape(client):
    r = client.get("/api/v1/can/recording/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "by_state" in data
    assert "total_rows" in data


def test_recording_summary_count(client, recording_session_id):
    r = client.get("/api/v1/can/recording/summary")
    assert r.get_json()["session_count"] >= 1


# ── Round 342: Recording session one-session summary ─────────────────────────

def test_recording_session_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such/summary")
    assert r.status_code == 404


def test_recording_session_summary_returns_200(client, recording_session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_session_id}/summary")
    assert r.status_code == 200


def test_recording_session_summary_shape(client, recording_session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_session_id}/summary")
    data = r.get_json()
    assert "session_id" in data
    assert "state" in data
    assert "rows" in data
    assert "duration_s" in data
    assert "signal_count" in data


# ── Round 343: CAN trace summary ─────────────────────────────────────────────

def test_can_trace_summary_returns_200(client):
    r = client.get("/api/v1/can/trace/summary")
    assert r.status_code == 200


def test_can_trace_summary_shape(client):
    r = client.get("/api/v1/can/trace/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "total_frames" in data
    assert "by_channel" in data


def test_can_trace_summary_types(client):
    r = client.get("/api/v1/can/trace/summary")
    data = r.get_json()
    assert isinstance(data["channel_count"], int)
    assert isinstance(data["total_frames"], int)
    assert isinstance(data["by_channel"], dict)


# ── Round 344: CAN log summary ────────────────────────────────────────────────

def test_can_log_summary_returns_200(client):
    r = client.get("/api/v1/can/log/summary")
    assert r.status_code == 200


def test_can_log_summary_shape(client):
    r = client.get("/api/v1/can/log/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_level" in data
    assert "by_source" in data
    assert "top_level" in data
    assert "top_source" in data


def test_can_log_summary_total_is_int(client):
    r = client.get("/api/v1/can/log/summary")
    assert isinstance(r.get_json()["total"], int)


# ── Round 345: Signal condition get ──────────────────────────────────────────

def test_signal_condition_get_unknown(client):
    r = client.get("/api/v1/can/signals/conditions/no_such")
    assert r.status_code == 404


def test_signal_condition_get_returns_200(client, condition_id):
    r = client.get(f"/api/v1/can/signals/conditions/{condition_id}")
    assert r.status_code == 200


def test_signal_condition_get_shape(client, condition_id):
    r = client.get(f"/api/v1/can/signals/conditions/{condition_id}")
    data = r.get_json()
    assert "id" in data
    assert "signal" in data


# ── Round 346: Edge rule get ──────────────────────────────────────────────────

def test_edge_rule_get_unknown(client):
    r = client.get("/api/v1/can/signals/edges/no_such")
    assert r.status_code == 404


def test_edge_rule_get_returns_200(client, edge_rule_id):
    r = client.get(f"/api/v1/can/signals/edges/{edge_rule_id}")
    assert r.status_code == 200


def test_edge_rule_get_shape(client, edge_rule_id):
    r = client.get(f"/api/v1/can/signals/edges/{edge_rule_id}")
    data = r.get_json()
    assert "id" in data
    assert "signal" in data


# ── Round 347: NM instance summary ───────────────────────────────────────────

def test_nm_instance_summary_unknown(client):
    r = client.get("/api/v1/can/nm/instances/no_such/summary")
    assert r.status_code == 404


def test_nm_instance_summary_shape(client):
    """Creating an NM instance and checking summary shape."""
    from opensdv.web.app import create_app
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    app = create_app()
    c = app.test_client()
    r = c.post("/api/v1/can/nm/instances",
               json={"channel": "vcan0", "nodes": {"ECU_A": 1}})
    if r.status_code == 201:
        sid = r.get_json()["session_id"]
        r2 = c.get(f"/api/v1/can/nm/instances/{sid}/summary")
        assert r2.status_code == 200
        data = r2.get_json()
        assert "session_id" in data
        assert "state" in data
        assert "node_count" in data


# ── Round 348: Channel summary ────────────────────────────────────────────────

def test_channel_summary_unknown(client):
    r = client.get("/api/v1/channels/no_such_channel/summary")
    assert r.status_code == 404


def test_channel_summary_returns_200(client):
    r = client.get("/api/v1/channels")
    channels = r.get_json().get("channels", [])
    if channels:
        name = channels[0]["name"]
        r2 = client.get(f"/api/v1/channels/{name}/summary")
        assert r2.status_code == 200


def test_channel_summary_shape(client):
    r = client.get("/api/v1/channels")
    channels = r.get_json().get("channels", [])
    if channels:
        name = channels[0]["name"]
        r2 = client.get(f"/api/v1/channels/{name}/summary")
        data = r2.get_json()
        assert "channel" in data
        assert "frame_count" in data
        assert "unique_can_ids" in data
        assert "fps_now" in data


# ── Round 349: CAN nodes summary ─────────────────────────────────────────────

def test_can_nodes_summary_returns_200(client):
    r = client.get("/api/v1/can/nodes/summary")
    assert r.status_code == 200


def test_can_nodes_summary_shape(client):
    r = client.get("/api/v1/can/nodes/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_state" in data


def test_can_nodes_summary_types(client):
    r = client.get("/api/v1/can/nodes/summary")
    data = r.get_json()
    assert isinstance(data["count"], int)
    assert isinstance(data["by_state"], dict)


# ── Round 350: Alert rules summary ────────────────────────────────────────────

def test_alert_rules_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/rules/summary")
    assert r.status_code == 200


def test_alert_rules_summary_shape(client):
    r = client.get("/api/v1/can/alerts/rules/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled" in data
    assert "by_type" in data


def test_alert_rules_summary_count(client, alert_rule_id):
    r = client.get("/api/v1/can/alerts/rules/summary")
    assert r.get_json()["rule_count"] >= 1
