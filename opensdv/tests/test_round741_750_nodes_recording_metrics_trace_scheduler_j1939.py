"""Rounds 741-750: nodes by-status count, node TX messages count, recording checkpoints/status,
CAN metrics/stats, trace counts, scheduler status, J1939 SPN count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 741: Nodes by status count condensed summary ───────────────────────

def test_nodes_status_count_returns_200(client):
    r = client.get("/api/v1/can/nodes/status/count/summary")
    assert r.status_code == 200


def test_nodes_status_count_shape(client):
    r = client.get("/api/v1/can/nodes/status/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_status" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["by_status"], dict)


# ── Round 742: Node TX messages count condensed summary ──────────────────────

def test_node_tx_messages_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_742/messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_tx_messages_count_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/messages/count/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "message_count" in data
    assert isinstance(data["message_count"], int)


# ── Round 743: Recording checkpoints count condensed summary ─────────────────

def test_recording_checkpoints_count_returns_200(client):
    r = client.get("/api/v1/can/recording/checkpoints/count/summary")
    assert r.status_code == 200


def test_recording_checkpoints_count_shape(client):
    r = client.get("/api/v1/can/recording/checkpoints/count/summary")
    data = r.get_json()
    assert "checkpoint_count" in data
    assert isinstance(data["checkpoint_count"], int)
    assert data["checkpoint_count"] >= 0


# ── Round 744: Recording status condensed summary ────────────────────────────

def test_recording_status_returns_200(client):
    r = client.get("/api/v1/can/recording/status/summary")
    assert r.status_code == 200


def test_recording_status_shape(client):
    r = client.get("/api/v1/can/recording/status/summary")
    data = r.get_json()
    assert "active" in data
    assert "rows" in data
    assert isinstance(data["active"], bool)
    assert isinstance(data["rows"], int)


# ── Round 745: CAN metrics condensed summary ─────────────────────────────────

def test_can_metrics_returns_200(client):
    r = client.get("/api/v1/can/metrics/summary")
    assert r.status_code == 200


def test_can_metrics_shape(client):
    r = client.get("/api/v1/can/metrics/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "total_frames" in data
    assert isinstance(data["channel_count"], int)
    assert isinstance(data["total_frames"], int)


# ── Round 746: CAN stats condensed summary ───────────────────────────────────

def test_can_stats_returns_200(client):
    r = client.get("/api/v1/can/stats/summary")
    assert r.status_code == 200


def test_can_stats_shape(client):
    r = client.get("/api/v1/can/stats/summary")
    data = r.get_json()
    assert "channel" in data
    assert "total_frames" in data
    assert "bus_load_percent" in data
    assert isinstance(data["total_frames"], int)


# ── Round 747: Trace frame count condensed summary ───────────────────────────

def test_can_trace_count_returns_200(client):
    r = client.get("/api/v1/can/trace/count/summary")
    assert r.status_code == 200


def test_can_trace_count_shape(client):
    r = client.get("/api/v1/can/trace/count/summary")
    data = r.get_json()
    assert "channel" in data
    assert "frame_count" in data
    assert isinstance(data["frame_count"], int)
    assert data["frame_count"] >= 0


# ── Round 748: Trace recent count condensed summary ──────────────────────────

def test_can_trace_recent_count_returns_200(client):
    r = client.get("/api/v1/can/trace/recent/count/summary")
    assert r.status_code == 200


def test_can_trace_recent_count_shape(client):
    r = client.get("/api/v1/can/trace/recent/count/summary")
    data = r.get_json()
    assert "channel" in data
    assert "recent_count" in data
    assert isinstance(data["recent_count"], int)
    assert data["recent_count"] >= 0


# ── Round 749: Scheduler status condensed summary ────────────────────────────

def test_scheduler_status_returns_200(client):
    r = client.get("/api/v1/can/scheduler/status/summary")
    assert r.status_code == 200


def test_scheduler_status_shape(client):
    r = client.get("/api/v1/can/scheduler/status/summary")
    data = r.get_json()
    assert "running" in data
    assert "tick_hz" in data
    assert "task_count" in data
    assert isinstance(data["running"], bool)
    assert isinstance(data["task_count"], int)


# ── Round 750: J1939 SPNs count condensed summary ────────────────────────────

def test_j1939_spns_count_returns_200(client):
    r = client.get("/api/v1/j1939/spns/count/summary")
    assert r.status_code == 200


def test_j1939_spns_count_shape(client):
    r = client.get("/api/v1/j1939/spns/count/summary")
    data = r.get_json()
    assert "spn_count" in data
    assert isinstance(data["spn_count"], int)
    assert data["spn_count"] >= 0
