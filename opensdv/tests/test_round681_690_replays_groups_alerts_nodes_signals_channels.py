"""Rounds 681-690: replay status/frames/speed/filename, signal group signals count,
most-triggered alert, node channel name, signal forced state,
nodes error-active count, channel seq total."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp_681", "signals": ["SIG_A", "SIG_B"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Rounds 681-684: Replay session condensed summaries ───────────────────────

def test_replay_status_unknown(client):
    r = client.get("/api/v1/can/replays/no_such_681/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_replay_frames_sent_unknown(client):
    r = client.get("/api/v1/can/replays/no_such_682/frames-sent/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_replay_speed_unknown(client):
    r = client.get("/api/v1/can/replays/no_such_683/speed/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_replay_filename_unknown(client):
    r = client.get("/api/v1/can/replays/no_such_684/filename/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 685: Signal group signals count condensed summary ──────────────────

def test_signal_group_signals_count_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_685/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_signals_count_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/signals/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)
    assert data["signal_count"] == 2


# ── Round 686: Most-triggered alert signal condensed summary ─────────────────

def test_alerts_most_triggered_returns_200(client):
    r = client.get("/api/v1/can/alerts/most-triggered/summary")
    assert r.status_code == 200


def test_alerts_most_triggered_shape(client):
    r = client.get("/api/v1/can/alerts/most-triggered/summary")
    data = r.get_json()
    assert "most_triggered_signal" in data
    assert "most_triggered_count" in data
    assert isinstance(data["most_triggered_count"], int)


# ── Round 687: Node assigned channel name condensed summary ──────────────────

def test_node_channel_name_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_687/channel/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_channel_name_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/channel/name/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "channel" in data


# ── Round 688: Signal forced state condensed summary ─────────────────────────

def test_signal_forced_state_not_forced(client):
    r = client.get("/api/v1/can/signals/NOTFORCED_688/forced/state/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "forced" in data
    assert data["forced"] is False
    assert data["forced_value"] is None


def test_signal_forced_state_after_force(client):
    client.put("/api/v1/can/signals/FORCED_688/force", json={"value": 42.0})
    r = client.get("/api/v1/can/signals/FORCED_688/forced/state/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert data["forced"] is True
    assert data["forced_value"] == 42.0


# ── Round 689: Nodes in error-active state count condensed summary ────────────

def test_nodes_error_active_count_returns_200(client):
    r = client.get("/api/v1/can/nodes/error-active/count/summary")
    assert r.status_code == 200


def test_nodes_error_active_count_shape(client):
    r = client.get("/api/v1/can/nodes/error-active/count/summary")
    data = r.get_json()
    assert "error_active_count" in data
    assert "total" in data
    assert isinstance(data["error_active_count"], int)
    assert data["error_active_count"] <= data["total"]


# ── Round 690: Channel seq total frames delivered condensed summary ───────────

def test_channel_seq_total_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_690/seq/total/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_seq_total_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/seq/total/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "total_delivered" in data
    assert "buffered" in data
    assert isinstance(data["total_delivered"], int)
    assert isinstance(data["buffered"], int)
