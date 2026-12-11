"""Rounds 401-410: node messages/rx/tx, condition/edge summaries, scripts, ODX services, traffic, recording."""
import io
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
                    json={"name": "ECU_401", "role": "ECU", "tx_messages": []})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def cond_id(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "Speed", "op": "gt", "threshold": 100.0})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def edge_rule_id(client):
    r = client.post("/api/v1/can/signals/edges",
                    json={"signal": "Speed", "threshold": 50.0, "direction": "rising"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def odx_id(client):
    odx_content = """<?xml version="1.0" encoding="utf-8"?>
<ODX MODEL-VERSION="2.2.0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <SHORT-NAME>TestODX401</SHORT-NAME>
  <DIAG-LAYER-CONTAINER>
    <ECU-SHARED-DATAS>
      <ECU-SHARED-DATA>
        <SHORT-NAME>ECU1</SHORT-NAME>
        <DIAG-COMMS/>
      </ECU-SHARED-DATA>
    </ECU-SHARED-DATAS>
  </DIAG-LAYER-CONTAINER>
</ODX>"""
    r = client.post("/api/v1/odx",
                    data={"file": (io.BytesIO(odx_content.encode()), "test_401.odx-d")},
                    content_type="multipart/form-data")
    if r.status_code != 201:
        pytest.skip(f"ODX upload failed: {r.get_data(as_text=True)}")
    return r.get_json()["id"]


@pytest.fixture
def traffic_profile_id(client):
    r = client.post("/api/v1/can/traffic",
                    json={"name": "TestProfile401", "channel": "vcan0",
                          "messages": [{"can_id": 0x300, "data": "AABBCCDD", "period_ms": 100}]})
    if r.status_code != 201:
        pytest.skip(f"Traffic profile creation failed: {r.get_data(as_text=True)}")
    return r.get_json()["profile"]["id"]


# ── Round 401: CAN node TX messages ──────────────────────────────────────────

def test_can_node_messages_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such/messages")
    assert r.status_code == 404


def test_can_node_messages_returns_200(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/messages")
    assert r.status_code == 200


def test_can_node_messages_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/messages")
    data = r.get_json()
    assert "node_id" in data
    assert "messages" in data
    assert "count" in data


# ── Round 402: Signal condition condensed summary ─────────────────────────────

def test_signal_condition_summary_unknown(client):
    r = client.get("/api/v1/can/signals/conditions/no_such/summary")
    assert r.status_code == 404


def test_signal_condition_summary_returns_200(client, cond_id):
    r = client.get(f"/api/v1/can/signals/conditions/{cond_id}/summary")
    assert r.status_code == 200


def test_signal_condition_summary_shape(client, cond_id):
    r = client.get(f"/api/v1/can/signals/conditions/{cond_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "signal" in data
    assert "op" in data
    assert "threshold" in data


# ── Round 403: Edge rule condensed summary ────────────────────────────────────

def test_edge_rule_summary_unknown(client):
    r = client.get("/api/v1/can/signals/edges/no_such/summary")
    assert r.status_code == 404


def test_edge_rule_summary_returns_200(client, edge_rule_id):
    r = client.get(f"/api/v1/can/signals/edges/{edge_rule_id}/summary")
    assert r.status_code == 200


def test_edge_rule_summary_shape(client, edge_rule_id):
    r = client.get(f"/api/v1/can/signals/edges/{edge_rule_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "signal" in data
    assert "direction" in data


# ── Round 404: Script condensed summary ──────────────────────────────────────

def test_script_summary_unknown(client):
    r = client.get("/api/v1/scripts/no_such_script/summary")
    assert r.status_code == 404


# ── Round 405: ODX services summary ──────────────────────────────────────────

def test_odx_services_summary_unknown(client):
    r = client.get("/api/v1/odx/no_such/services/summary")
    assert r.status_code == 404


def test_odx_services_summary_returns_200(client, odx_id):
    r = client.get(f"/api/v1/odx/{odx_id}/services/summary")
    assert r.status_code == 200


def test_odx_services_summary_shape(client, odx_id):
    r = client.get(f"/api/v1/odx/{odx_id}/services/summary")
    data = r.get_json()
    assert "id" in data
    assert "service_count" in data
    assert "by_semantic" in data


# ── Round 406: CAN node TX count ─────────────────────────────────────────────

def test_can_node_tx_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such/tx-count")
    assert r.status_code == 404


def test_can_node_tx_count_returns_200(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/tx-count")
    assert r.status_code == 200


def test_can_node_tx_count_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/tx-count")
    data = r.get_json()
    assert "node_id" in data
    assert "sent" in data
    assert "received" in data


# ── Round 407: Traffic profile messages ──────────────────────────────────────

def test_traffic_profile_messages_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such/messages")
    assert r.status_code == 404


def test_traffic_profile_messages_returns_200(client, traffic_profile_id):
    r = client.get(f"/api/v1/can/traffic/{traffic_profile_id}/messages")
    assert r.status_code == 200


def test_traffic_profile_messages_shape(client, traffic_profile_id):
    r = client.get(f"/api/v1/can/traffic/{traffic_profile_id}/messages")
    data = r.get_json()
    assert "profile_id" in data
    assert "messages" in data
    assert "count" in data
    assert data["count"] >= 1


# ── Round 408: Recording session frames summary ───────────────────────────────

def test_recording_session_frames_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such/frames/summary")
    assert r.status_code == 404


def test_recording_session_frames_summary_shape(client):
    r = client.post("/api/v1/can/recording/sessions", json={"name": "test_408"})
    if r.status_code == 201:
        sid = r.get_json()["id"]
        r2 = client.get(f"/api/v1/can/recording/sessions/{sid}/frames/summary")
        assert r2.status_code == 200
        data = r2.get_json()
        assert "session_id" in data
        assert "rows" in data


# ── Round 409: CAN node RX messages ──────────────────────────────────────────

def test_can_node_rx_messages_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such/rx-messages")
    assert r.status_code == 404


def test_can_node_rx_messages_returns_200(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/rx-messages")
    assert r.status_code == 200


def test_can_node_rx_messages_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/rx-messages")
    data = r.get_json()
    assert "node_id" in data
    assert "rx_messages" in data
    assert "count" in data


# ── Round 410: A2L measurements summary ──────────────────────────────────────

def test_a2l_measurements_summary_unknown(client):
    r = client.get("/api/v1/a2l/no_such/measurements/summary")
    assert r.status_code == 404
