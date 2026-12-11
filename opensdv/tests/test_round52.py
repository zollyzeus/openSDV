"""Round 52: node group operations — start_group/stop_group, REST endpoints."""
import pytest
from unittest.mock import MagicMock, patch
from opensdv.core.nodes import NodeRegistry


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_registry():
    reg = NodeRegistry(channel="vcan0")
    return reg


def _add_fake_node(reg, name):
    node = MagicMock()
    node.name = name
    node.id = f"id_{name}"
    node.start = MagicMock()
    node.stop = MagicMock()
    reg.nodes[node.id] = node
    return node


# ── 52.1 NodeRegistry.start_group ────────────────────────────────────────────

def test_start_group_returns_results():
    reg = _make_registry()
    _add_fake_node(reg, "ECU_A")
    _add_fake_node(reg, "ECU_B")
    results = reg.start_group(["ECU_A", "ECU_B"])
    assert len(results) == 2


def test_start_group_ok_true_for_existing():
    reg = _make_registry()
    _add_fake_node(reg, "ECU_A")
    results = reg.start_group(["ECU_A"])
    r = next(r for r in results if r["name"] == "ECU_A")
    assert r["ok"] is True
    assert r["error"] is None


def test_start_group_calls_start():
    reg = _make_registry()
    node = _add_fake_node(reg, "ECU_A")
    reg.start_group(["ECU_A"])
    node.start.assert_called_once()


def test_start_group_missing_node_ok_false():
    reg = _make_registry()
    results = reg.start_group(["NO_SUCH_NODE"])
    r = results[0]
    assert r["ok"] is False
    assert "not found" in r["error"]


def test_start_group_mixed_results():
    reg = _make_registry()
    _add_fake_node(reg, "ECU_A")
    results = reg.start_group(["ECU_A", "MISSING"])
    ok_names = {r["name"] for r in results if r["ok"]}
    fail_names = {r["name"] for r in results if not r["ok"]}
    assert "ECU_A" in ok_names
    assert "MISSING" in fail_names


def test_start_group_exception_captured():
    reg = _make_registry()
    node = _add_fake_node(reg, "ECU_A")
    node.start.side_effect = RuntimeError("boot failed")
    results = reg.start_group(["ECU_A"])
    r = results[0]
    assert r["ok"] is False
    assert "boot failed" in r["error"]


# ── 52.2 NodeRegistry.stop_group ─────────────────────────────────────────────

def test_stop_group_returns_results():
    reg = _make_registry()
    _add_fake_node(reg, "ECU_X")
    results = reg.stop_group(["ECU_X"])
    assert len(results) == 1


def test_stop_group_calls_stop():
    reg = _make_registry()
    node = _add_fake_node(reg, "ECU_X")
    reg.stop_group(["ECU_X"])
    node.stop.assert_called_once()


def test_stop_group_missing_node_ok_false():
    reg = _make_registry()
    results = reg.stop_group(["GHOST"])
    assert results[0]["ok"] is False


def test_stop_group_result_shape():
    reg = _make_registry()
    _add_fake_node(reg, "ECU_X")
    r = reg.stop_group(["ECU_X"])[0]
    assert "name" in r
    assert "ok" in r
    assert "error" in r


# ── 52.3 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _create_node(client, name):
    r = client.post("/api/v1/can/nodes",
                    json={"name": name, "role": "ECU",
                          "tx_messages": [{"name": "MSG1", "id": "0x100",
                                           "period_ms": 100, "dlc": 8,
                                           "signals": []}]})
    return r.get_json()


def test_group_start_200(client):
    r = client.post("/api/v1/can/nodes/group/start",
                    json={"names": ["NONEXISTENT_ECU"]})
    assert r.status_code == 200


def test_group_start_response_shape(client):
    r = client.post("/api/v1/can/nodes/group/start",
                    json={"names": ["NONEXISTENT_ECU"]})
    body = r.get_json()
    assert "results" in body
    assert "started" in body
    assert "total" in body


def test_group_start_empty_names_400(client):
    r = client.post("/api/v1/can/nodes/group/start", json={"names": []})
    assert r.status_code == 400


def test_group_start_missing_names_400(client):
    r = client.post("/api/v1/can/nodes/group/start", json={})
    assert r.status_code == 400


def test_group_stop_200(client):
    r = client.post("/api/v1/can/nodes/group/stop",
                    json={"names": ["NONEXISTENT_ECU"]})
    assert r.status_code == 200


def test_group_stop_response_shape(client):
    r = client.post("/api/v1/can/nodes/group/stop",
                    json={"names": ["NONEXISTENT_ECU"]})
    body = r.get_json()
    assert "results" in body
    assert "stopped" in body
    assert "total" in body


def test_group_stop_empty_names_400(client):
    r = client.post("/api/v1/can/nodes/group/stop", json={"names": []})
    assert r.status_code == 400


def test_group_start_counts_started(client):
    r = client.post("/api/v1/can/nodes/group/start",
                    json={"names": ["A", "B", "C"]})
    body = r.get_json()
    assert body["total"] == 3
    assert body["started"] <= 3


def test_group_stop_counts_stopped(client):
    r = client.post("/api/v1/can/nodes/group/stop",
                    json={"names": ["A", "B"]})
    body = r.get_json()
    assert body["total"] == 2


def test_group_start_not_found_reflected_in_results(client):
    r = client.post("/api/v1/can/nodes/group/start",
                    json={"names": ["DEFINITELY_NOT_A_NODE"]})
    results = r.get_json()["results"]
    assert any(res["ok"] is False for res in results)
