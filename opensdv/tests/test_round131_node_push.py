"""Round 131: node_state WebSocket push on node start/stop."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_start_node_emits_node_state(client):
    from opensdv.core import events
    events.reset_backlog()

    r = client.post("/api/v1/can/nodes", json={
        "name": "push-test-node-131a", "channel": "vcan0", "role": "ECU"
    })
    assert r.status_code in (200, 201)
    node_id = r.get_json()["id"]

    client.post(f"/api/v1/can/nodes/{node_id}/start")

    entries = events.backlog(event="node_state")
    assert any(e["data"].get("id") == node_id for e in entries), \
        "node_state event not emitted after start"


def test_stop_node_emits_node_state(client):
    from opensdv.core import events
    events.reset_backlog()

    r = client.post("/api/v1/can/nodes", json={
        "name": "push-stop-node-131b", "channel": "vcan0", "role": "ECU"
    })
    assert r.status_code in (200, 201)
    node_id = r.get_json()["id"]

    client.post(f"/api/v1/can/nodes/{node_id}/stop")

    entries = events.backlog(event="node_state")
    assert any(e["data"].get("id") == node_id for e in entries), \
        "node_state event not emitted after stop"


def test_node_state_payload_has_required_fields(client):
    from opensdv.core import events
    events.reset_backlog()

    r = client.post("/api/v1/can/nodes", json={
        "name": "push-payload-node-131c", "channel": "vcan0", "role": "ECU"
    })
    assert r.status_code in (200, 201)
    node_id = r.get_json()["id"]

    client.post(f"/api/v1/can/nodes/{node_id}/stop")

    entries = events.backlog(event="node_state")
    matching = [e for e in entries if e["data"].get("id") == node_id]
    assert matching, "No node_state event found"
    payload = matching[-1]["data"]
    assert "status" in payload
    assert "id" in payload
    assert "name" in payload
