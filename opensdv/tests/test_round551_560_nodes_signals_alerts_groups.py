"""Rounds 551-560: nodes status/count summaries, known signals summary,
node messages/script/rate summaries, alerts active/rules count summaries,
signal groups count summary."""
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
                    json={"name": "ECU_551", "role": "ECU", "channel": "can0"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Node creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def node_name(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}")
    if r.status_code != 200:
        pytest.skip("Node get failed")
    return r.get_json().get("name", "ECU_551")


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp551", "signals": ["RPM"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 551: CAN nodes status aggregate condensed summary ──────────────────

def test_all_nodes_status_summary_returns_200(client):
    r = client.get("/api/v1/can/nodes/status/summary")
    assert r.status_code == 200


def test_all_nodes_status_summary_shape(client):
    r = client.get("/api/v1/can/nodes/status/summary")
    data = r.get_json()
    assert "total" in data
    assert "running" in data
    assert "stopped" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["running"], int)


def test_all_nodes_status_summary_reflects_node(client, node_id):
    r = client.get("/api/v1/can/nodes/status/summary")
    data = r.get_json()
    assert data["total"] >= 1


# ── Round 552: CAN node status condensed summary (by name) ───────────────────

def test_one_node_status_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/status/no_such_552/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_one_node_status_summary_shape(client, node_name):
    r = client.get(f"/api/v1/can/nodes/status/{node_name}/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "status" in data
    assert "role" in data


# ── Round 553: Known signals condensed summary ────────────────────────────────

def test_known_signals_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/known/summary")
    assert r.status_code == 200


def test_known_signals_summary_shape(client):
    r = client.get("/api/v1/can/signals/known/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)


# ── Round 554: CAN node TX messages condensed summary ────────────────────────

def test_can_node_messages_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_554/messages/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_node_messages_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/messages/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "message_count" in data
    assert isinstance(data["message_count"], int)


# ── Round 555: CAN node script condensed summary ─────────────────────────────

def test_get_node_script_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_555/script/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_get_node_script_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/script/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "has_script" in data
    assert "line_count" in data
    assert isinstance(data["has_script"], bool)
    assert isinstance(data["line_count"], int)


# ── Round 556: CAN node TX rate condensed summary ────────────────────────────

def test_node_tx_rate_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_556/rate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_tx_rate_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/rate/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "fps_now" in data
    assert isinstance(data["fps_now"], (int, float))


# ── Round 557: CAN nodes aggregate count by role ─────────────────────────────

def test_can_nodes_count_summary_returns_200(client):
    r = client.get("/api/v1/can/nodes/count/summary")
    assert r.status_code == 200


def test_can_nodes_count_summary_shape(client):
    r = client.get("/api/v1/can/nodes/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_role" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["by_role"], dict)


def test_can_nodes_count_summary_reflects_node(client, node_id):
    r = client.get("/api/v1/can/nodes/count/summary")
    data = r.get_json()
    assert data["total"] >= 1


# ── Round 558: CAN alerts active count condensed summary ─────────────────────

def test_alerts_active_count_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/active/count/summary")
    assert r.status_code == 200


def test_alerts_active_count_summary_shape(client):
    r = client.get("/api/v1/can/alerts/active/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert isinstance(data["active_count"], int)


# ── Round 559: CAN alert rules count condensed summary ───────────────────────

def test_alerts_rules_count_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/rules/count/summary")
    assert r.status_code == 200


def test_alerts_rules_count_summary_shape(client):
    r = client.get("/api/v1/can/alerts/rules/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "enabled" in data
    assert "disabled" in data
    assert isinstance(data["total"], int)


# ── Round 560: Signal groups aggregate count condensed summary ────────────────

def test_signal_groups_count_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/groups/count/summary")
    assert r.status_code == 200


def test_signal_groups_count_summary_shape(client):
    r = client.get("/api/v1/can/signals/groups/count/summary")
    data = r.get_json()
    assert "group_count" in data
    assert isinstance(data["group_count"], int)


def test_signal_groups_count_summary_reflects_group(client, group_id):
    r = client.get("/api/v1/can/signals/groups/count/summary")
    data = r.get_json()
    assert data["group_count"] >= 1
