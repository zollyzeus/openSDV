"""Rounds 841-850: J1939 PGNs list, nodes list, presets list, routing rules list,
webhooks list, recording checkpoints list, recording session signals list,
node RX messages list, replay metrics count, NM instances list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 841: J1939 PGNs list condensed summary ─────────────────────────────

def test_j1939_pgns_list_returns_200(client):
    r = client.get("/api/v1/can/j1939/pgns/list/summary")
    assert r.status_code == 200


def test_j1939_pgns_list_shape(client):
    r = client.get("/api/v1/can/j1939/pgns/list/summary")
    data = r.get_json()
    assert "pgn_count" in data
    assert "pgns" in data
    assert isinstance(data["pgn_count"], int)
    assert isinstance(data["pgns"], list)
    assert data["pgn_count"] >= 0


# ── Round 842: CAN nodes list condensed summary ───────────────────────────────

def test_can_nodes_list_returns_200(client):
    r = client.get("/api/v1/can/nodes/list/summary")
    assert r.status_code == 200


def test_can_nodes_list_shape(client):
    r = client.get("/api/v1/can/nodes/list/summary")
    data = r.get_json()
    assert "node_count" in data
    assert "nodes" in data
    assert isinstance(data["node_count"], int)
    assert isinstance(data["nodes"], list)


# ── Round 843: CAN presets list condensed summary ─────────────────────────────

def test_can_presets_list_returns_200(client):
    r = client.get("/api/v1/can/presets/list/summary")
    assert r.status_code == 200


def test_can_presets_list_shape(client):
    r = client.get("/api/v1/can/presets/list/summary")
    data = r.get_json()
    assert "preset_count" in data
    assert "presets" in data
    assert isinstance(data["preset_count"], int)
    assert isinstance(data["presets"], list)


# ── Round 844: Gateway routing rules list condensed summary ──────────────────

def test_routing_rules_list_returns_200(client):
    r = client.get("/api/v1/can/routing/rules/list/summary")
    assert r.status_code == 200


def test_routing_rules_list_shape(client):
    r = client.get("/api/v1/can/routing/rules/list/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "rules" in data
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["rules"], list)


# ── Round 845: Webhooks list condensed summary ───────────────────────────────

def test_webhooks_list_returns_200(client):
    r = client.get("/api/v1/can/webhooks/list/summary")
    assert r.status_code == 200


def test_webhooks_list_shape(client):
    r = client.get("/api/v1/can/webhooks/list/summary")
    data = r.get_json()
    assert "webhook_count" in data
    assert "webhooks" in data
    assert isinstance(data["webhook_count"], int)
    assert isinstance(data["webhooks"], list)


# ── Round 846: Recording checkpoints list condensed summary ──────────────────

def test_recording_checkpoints_list_returns_200(client):
    r = client.get("/api/v1/can/recording/checkpoints/list/summary")
    assert r.status_code == 200


def test_recording_checkpoints_list_shape(client):
    r = client.get("/api/v1/can/recording/checkpoints/list/summary")
    data = r.get_json()
    assert "checkpoint_count" in data
    assert "checkpoints" in data
    assert isinstance(data["checkpoint_count"], int)
    assert isinstance(data["checkpoints"], list)


# ── Round 847: Recording session signals list condensed summary ───────────────

def test_recording_session_signals_list_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_847/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 848: Node RX messages list condensed summary ───────────────────────

def test_node_rx_messages_list_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_848/rx-messages/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 849: Replay session metrics count condensed summary ─────────────────

def test_replay_metrics_count_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_849/metrics/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 850: NM instances list condensed summary ───────────────────────────

def test_nm_instances_list_returns_200(client):
    r = client.get("/api/v1/can/nm/instances/list/summary")
    assert r.status_code == 200


def test_nm_instances_list_shape(client):
    r = client.get("/api/v1/can/nm/instances/list/summary")
    data = r.get_json()
    assert "instance_count" in data
    assert "instances" in data
    assert isinstance(data["instance_count"], int)
    assert isinstance(data["instances"], list)
