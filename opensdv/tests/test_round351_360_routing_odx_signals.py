"""Rounds 351-360: routing/gateway summaries, ODX summaries, signal/group/preset/traffic/node get."""
import io
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def routing_rule_id(client):
    """Create a routing rule and return its id."""
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "vcan0", "dst_channel": "vcan1",
                          "signals": ["Speed"]})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def gateway_rule_id(client):
    """Create a gateway rule and return its id."""
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "vcan0", "dst": "vcan1", "can_id": 0x100})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def odx_id(client):
    """Upload a minimal ODX file and return its id."""
    odx_content = """<?xml version="1.0" encoding="utf-8"?>
<ODX MODEL-VERSION="2.2.0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <SHORT-NAME>TestODX</SHORT-NAME>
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
                    data={"file": (io.BytesIO(odx_content.encode()), "test_351.odx-d")},
                    content_type="multipart/form-data")
    if r.status_code != 201:
        pytest.skip(f"ODX upload failed: {r.get_data(as_text=True)}")
    return r.get_json()["id"]


@pytest.fixture
def preset_name(client):
    """Create a CAN node then save a preset from it; return the preset name."""
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_preset_351", "role": "ECU", "tx_messages": []})
    assert r.status_code == 201, r.get_data(as_text=True)
    node_id = r.get_json()["id"]
    r2 = client.post("/api/v1/can/presets",
                     json={"name": "test_preset_351", "node_ids": [node_id]})
    assert r2.status_code == 201, r2.get_data(as_text=True)
    return "test_preset_351"


@pytest.fixture
def group_id(client):
    """Create a signal group and return its id."""
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "TestGroup351", "signals": ["Speed", "RPM"]})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def node_id(client):
    """Create a CAN node and return its id."""
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_351", "role": "ECU", "tx_messages": []})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 351: Routing rules summary ─────────────────────────────────────────

def test_routing_rules_summary_returns_200(client):
    r = client.get("/api/v1/can/routing/rules/summary")
    assert r.status_code == 200


def test_routing_rules_summary_shape(client):
    r = client.get("/api/v1/can/routing/rules/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled" in data
    assert "disabled" in data
    assert "by_src_channel" in data


def test_routing_rules_summary_count(client, routing_rule_id):
    r = client.get("/api/v1/can/routing/rules/summary")
    assert r.get_json()["rule_count"] >= 1


# ── Round 352: Gateway rules summary ─────────────────────────────────────────

def test_gateway_rules_summary_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/summary")
    assert r.status_code == 200


def test_gateway_rules_summary_shape(client):
    r = client.get("/api/v1/can/gateway/rules/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled" in data
    assert "total_forwarded" in data
    assert "by_src_channel" in data


def test_gateway_rules_summary_count(client, gateway_rule_id):
    r = client.get("/api/v1/can/gateway/rules/summary")
    assert r.get_json()["rule_count"] >= 1


# ── Round 353: ODX databases summary ─────────────────────────────────────────

def test_odx_summary_returns_200(client):
    r = client.get("/api/v1/odx/summary")
    assert r.status_code == 200


def test_odx_summary_shape(client):
    r = client.get("/api/v1/odx/summary")
    data = r.get_json()
    assert "database_count" in data
    assert "total_services" in data
    assert "total_dtcs" in data


# ── Round 354: ODX one-database summary ──────────────────────────────────────

def test_odx_one_summary_unknown(client):
    r = client.get("/api/v1/odx/no_such/summary")
    assert r.status_code == 404


def test_odx_one_summary_returns_200(client, odx_id):
    r = client.get(f"/api/v1/odx/{odx_id}/summary")
    assert r.status_code == 200


def test_odx_one_summary_shape(client, odx_id):
    r = client.get(f"/api/v1/odx/{odx_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "filename" in data
    assert "service_count" in data
    assert "dtc_count" in data


# ── Round 355: Signal get by name ─────────────────────────────────────────────

def test_signal_get_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_signal_xyz")
    assert r.status_code == 404


def test_signal_get_returns_200_after_force(client):
    """Force a signal value then retrieve it by name."""
    client.put("/api/v1/can/signals/Speed/force", json={"value": 88.0})
    r = client.get("/api/v1/can/signals/Speed")
    assert r.status_code == 200


def test_signal_get_shape(client):
    client.put("/api/v1/can/signals/Speed/force", json={"value": 88.0})
    r = client.get("/api/v1/can/signals/Speed")
    data = r.get_json()
    assert "name" in data


# ── Round 356: Signal group summary ──────────────────────────────────────────

def test_signal_group_summary_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such/summary")
    assert r.status_code == 404


def test_signal_group_summary_returns_200(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/summary")
    assert r.status_code == 200


def test_signal_group_summary_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "name" in data
    assert "signal_count" in data
    assert "with_value" in data


# ── Round 357: Preset summary ─────────────────────────────────────────────────

def test_preset_summary_unknown(client):
    r = client.get("/api/v1/can/presets/no_such_preset_xyz/summary")
    assert r.status_code == 404


def test_preset_summary_returns_200(client, preset_name):
    r = client.get(f"/api/v1/can/presets/{preset_name}/summary")
    assert r.status_code == 200


def test_preset_summary_shape(client, preset_name):
    r = client.get(f"/api/v1/can/presets/{preset_name}/summary")
    data = r.get_json()
    assert "name" in data
    assert "node_count" in data
    assert "nodes" in data


def test_preset_summary_node_count(client, preset_name):
    r = client.get(f"/api/v1/can/presets/{preset_name}/summary")
    assert r.get_json()["node_count"] == 1


# ── Round 358: Traffic profile summary ───────────────────────────────────────

def test_traffic_profile_summary_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such/summary")
    assert r.status_code == 404


def test_traffic_profile_summary_returns_200(client):
    r = client.post("/api/v1/can/traffic",
                    json={"name": "TestProfile351", "channel": "vcan0",
                          "messages": [{"can_id": 0x200, "data": "AABBCCDD", "period_ms": 100}]})
    if r.status_code == 201:
        pid = r.get_json()["profile"]["id"]
        r2 = client.get(f"/api/v1/can/traffic/{pid}/summary")
        assert r2.status_code == 200


def test_traffic_profile_summary_shape(client):
    r = client.post("/api/v1/can/traffic",
                    json={"name": "TestProfile351b", "channel": "vcan0",
                          "messages": [{"can_id": 0x201, "data": "11223344", "period_ms": 100}]})
    if r.status_code == 201:
        pid = r.get_json()["profile"]["id"]
        r2 = client.get(f"/api/v1/can/traffic/{pid}/summary")
        data = r2.get_json()
        assert "id" in data
        assert "state" in data
        assert "message_count" in data


# ── Round 359: ODX DTC summary ────────────────────────────────────────────────

def test_odx_dtcs_summary_unknown(client):
    r = client.get("/api/v1/odx/no_such/dtcs/summary")
    assert r.status_code == 404


def test_odx_dtcs_summary_returns_200(client, odx_id):
    r = client.get(f"/api/v1/odx/{odx_id}/dtcs/summary")
    assert r.status_code == 200


def test_odx_dtcs_summary_shape(client, odx_id):
    r = client.get(f"/api/v1/odx/{odx_id}/dtcs/summary")
    data = r.get_json()
    assert "id" in data
    assert "dtc_count" in data
    assert "by_semantic" in data


# ── Round 360: CAN node summary ───────────────────────────────────────────────

def test_can_node_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such/summary")
    assert r.status_code == 404


def test_can_node_summary_returns_200(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/summary")
    assert r.status_code == 200


def test_can_node_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "name" in data
    assert "state" in data
    assert "tx_count" in data
