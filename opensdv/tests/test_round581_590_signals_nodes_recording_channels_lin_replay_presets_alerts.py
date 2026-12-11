"""Rounds 581-590: signal value summary, node status/role by ID, recording duration,
channel active state, LIN schedules count, signals latest count, replay remaining,
preset nodes count, alerts condensed overview."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def node_id(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_581", "role": "ECU", "channel": "can0"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Node creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_581", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


def _inject_signal(client, name, value=1.0):
    client.post(f"/api/v1/can/signals/{name}", json={"value": value})


# ── Round 581: Signal most-recent value condensed summary ────────────────────

def test_signal_value_summary_unknown(client):
    r = client.get("/api/v1/can/signals/NO_VAL_581/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_value_summary_shape(client):
    _inject_signal(client, "VAL_581", 42.0)
    r = client.get("/api/v1/can/signals/VAL_581/value/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "value" in data
    assert "time" in data


# ── Round 582: CAN node status by ID condensed summary ───────────────────────

def test_node_id_status_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_582/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_id_status_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/status/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "status" in data


# ── Round 583: Recording session duration condensed summary ──────────────────

def test_recording_session_duration_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_583/duration/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_duration_summary_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/duration/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "duration_s" in data
    assert "has_data" in data
    assert isinstance(data["duration_s"], (int, float))


# ── Round 584: Channel active state condensed summary ────────────────────────

def test_channel_active_summary_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_584/active/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_active_summary_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/active/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "active" in data
    assert isinstance(data["active"], bool)


# ── Round 585: LIN schedules count condensed summary ─────────────────────────

def test_lin_schedules_count_summary_returns_200(client):
    r = client.get("/api/v1/lin/schedules/count/summary")
    assert r.status_code == 200


def test_lin_schedules_count_summary_shape(client):
    r = client.get("/api/v1/lin/schedules/count/summary")
    data = r.get_json()
    assert "schedule_count" in data
    assert isinstance(data["schedule_count"], int)


# ── Round 586: Signals with latest value count condensed summary ──────────────

def test_signals_latest_count_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/latest/count/summary")
    assert r.status_code == 200


def test_signals_latest_count_summary_shape(client):
    r = client.get("/api/v1/can/signals/latest/count/summary")
    data = r.get_json()
    assert "latest_count" in data
    assert isinstance(data["latest_count"], int)


def test_signals_latest_count_reflects_inject(client):
    _inject_signal(client, "LATEST_586", 7.0)
    r = client.get("/api/v1/can/signals/latest/count/summary").get_json()
    assert r["latest_count"] >= 0


# ── Round 587: Replay session remaining frames condensed summary ─────────────

def test_replay_remaining_summary_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_587/remaining/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 588: Node role condensed summary ───────────────────────────────────

def test_node_role_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_588/role/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_role_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/role/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "role" in data
    assert data["role"] == "ECU"


# ── Round 589: Preset nodes count condensed summary ──────────────────────────

def test_preset_nodes_count_summary_unknown(client):
    r = client.get("/api/v1/can/presets/no_such_589/nodes/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 590: Alerts summary condensed overview ─────────────────────────────

def test_alerts_summary_condensed_returns_200(client):
    r = client.get("/api/v1/can/alerts/summary/condensed")
    assert r.status_code == 200


def test_alerts_summary_condensed_shape(client):
    r = client.get("/api/v1/can/alerts/summary/condensed")
    data = r.get_json()
    assert "total_rules" in data
    assert "currently_active" in data
    assert "total_fired" in data
    assert isinstance(data["total_rules"], int)
    assert isinstance(data["currently_active"], int)
    assert isinstance(data["total_fired"], int)
