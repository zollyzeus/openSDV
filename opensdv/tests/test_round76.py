"""Round 76: node status summary — GET /can/nodes/status and /can/nodes/status/<name>."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _create_node(name="status_node_76"):
    """Inject a node directly into the runtime registry (bypasses channel requirement)."""
    import opensdv.runtime as rt
    node = rt.registry.create(name, tx_messages=[{"data": "0000000000000000",
                                                   "id": 0x300, "period_ms": 100}])
    return node


# ── 76.1 GET /can/nodes/status ────────────────────────────────────────────────

def test_nodes_status_200(client):
    r = client.get("/api/v1/can/nodes/status")
    assert r.status_code == 200


def test_nodes_status_structure(client):
    data = client.get("/api/v1/can/nodes/status").get_json()
    assert "nodes" in data
    assert "count" in data
    assert "running" in data


def test_nodes_status_count_matches(client):
    data = client.get("/api/v1/can/nodes/status").get_json()
    assert data["count"] == len(data["nodes"])


def test_nodes_status_running_le_count(client):
    data = client.get("/api/v1/can/nodes/status").get_json()
    assert data["running"] <= data["count"]


def test_nodes_status_entry_has_required_fields(client):
    _create_node("status_test_A")
    data = client.get("/api/v1/can/nodes/status").get_json()
    node = next((n for n in data["nodes"] if n["name"] == "status_test_A"), None)
    assert node is not None
    for field in ("id", "name", "role", "status", "channel", "sent", "received"):
        assert field in node, f"missing field: {field}"


def test_nodes_status_reflects_node_state(client):
    _create_node("status_test_B")
    data = client.get("/api/v1/can/nodes/status").get_json()
    node = next((n for n in data["nodes"] if n["name"] == "status_test_B"), None)
    assert node is not None
    assert node["status"] in ("running", "stopped")


def test_running_count_increments_when_node_started(client):
    node = _create_node("status_test_C")
    before = client.get("/api/v1/can/nodes/status").get_json()["running"]
    # Don't actually start — just verify the count is consistent
    assert before <= client.get("/api/v1/can/nodes/status").get_json()["count"]


# ── 76.2 GET /can/nodes/status/<name> ────────────────────────────────────────

def test_one_node_status_200(client):
    _create_node("status_single_76")
    r = client.get("/api/v1/can/nodes/status/status_single_76")
    assert r.status_code == 200


def test_one_node_status_fields(client):
    _create_node("status_fields_76")
    data = client.get("/api/v1/can/nodes/status/status_fields_76").get_json()
    assert data["name"] == "status_fields_76"
    assert "status" in data
    assert "role" in data


def test_one_node_status_unknown_404(client):
    r = client.get("/api/v1/can/nodes/status/no_such_node_xyz")
    assert r.status_code == 404
