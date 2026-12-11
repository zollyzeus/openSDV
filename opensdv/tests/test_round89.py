"""Round 89: Network Management (NM) REST surface."""
import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture(autouse=True)
def clear_sessions():
    from opensdv.web import _nm_sessions
    _nm_sessions.nm_sessions.clear()
    yield
    _nm_sessions.nm_sessions.clear()


def _make_nm(client):
    return client.post("/api/v1/can/nm/instances",
                       json={"channel": "vcan0",
                             "nodes": {"ECU_A": 1, "ECU_B": 2}}).get_json()


# ── 89.1 POST /can/nm/instances ──────────────────────────────────────────────

def test_nm_create_201(client):
    r = client.post("/api/v1/can/nm/instances",
                    json={"channel": "vcan0", "nodes": {"A": 1}})
    assert r.status_code == 201


def test_nm_create_has_session_id(client):
    data = _make_nm(client)
    assert "session_id" in data
    assert data["session_id"].startswith("nm_")


def test_nm_create_missing_nodes_400(client):
    r = client.post("/api/v1/can/nm/instances", json={"channel": "vcan0"})
    assert r.status_code == 400


def test_nm_create_has_state(client):
    data = _make_nm(client)
    assert "state" in data


# ── 89.2 GET /can/nm/instances ───────────────────────────────────────────────

def test_nm_list_200(client):
    r = client.get("/api/v1/can/nm/instances")
    assert r.status_code == 200
    assert "instances" in r.get_json()


def test_nm_list_includes_created(client):
    sid = _make_nm(client)["session_id"]
    data = client.get("/api/v1/can/nm/instances").get_json()
    assert any(i["session_id"] == sid for i in data["instances"])


# ── 89.3 GET /can/nm/instances/<id> ──────────────────────────────────────────

def test_nm_get_200(client):
    sid = _make_nm(client)["session_id"]
    r = client.get(f"/api/v1/can/nm/instances/{sid}")
    assert r.status_code == 200


def test_nm_get_404(client):
    r = client.get("/api/v1/can/nm/instances/no_such")
    assert r.status_code == 404


def test_nm_get_has_nodes(client):
    sid = _make_nm(client)["session_id"]
    data = client.get(f"/api/v1/can/nm/instances/{sid}").get_json()
    assert "nodes" in data


# ── 89.4 NM node request-sleep and request-bus ───────────────────────────────

def test_nm_request_sleep_200(client):
    sid = _make_nm(client)["session_id"]
    r = client.post(f"/api/v1/can/nm/instances/{sid}/nodes/ECU_A/request-sleep")
    assert r.status_code == 200


def test_nm_request_bus_200(client):
    sid = _make_nm(client)["session_id"]
    client.post(f"/api/v1/can/nm/instances/{sid}/nodes/ECU_A/request-sleep")
    r = client.post(f"/api/v1/can/nm/instances/{sid}/nodes/ECU_A/request-bus")
    assert r.status_code == 200


def test_nm_request_sleep_unknown_node_404(client):
    sid = _make_nm(client)["session_id"]
    r = client.post(f"/api/v1/can/nm/instances/{sid}/nodes/NO_NODE/request-sleep")
    assert r.status_code == 404


# ── 89.5 DELETE /can/nm/instances/<id> ───────────────────────────────────────

def test_nm_delete_204(client):
    sid = _make_nm(client)["session_id"]
    r = client.delete(f"/api/v1/can/nm/instances/{sid}")
    assert r.status_code == 204


def test_nm_delete_404(client):
    r = client.delete("/api/v1/can/nm/instances/no_such")
    assert r.status_code == 404


def test_nm_delete_removes_from_list(client):
    sid = _make_nm(client)["session_id"]
    client.delete(f"/api/v1/can/nm/instances/{sid}")
    data = client.get("/api/v1/can/nm/instances").get_json()
    assert not any(i["session_id"] == sid for i in data["instances"])
