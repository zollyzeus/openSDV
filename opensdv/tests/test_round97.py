"""Round 97: Fault injection improvements (list, batch, schedule, history)."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture(autouse=True)
def clear_faults():
    from opensdv.core.faults import INJECTOR
    INJECTOR.clear()
    yield
    INJECTOR.clear()


# ── 97.1 GET /can/faults ─────────────────────────────────────────────────────

def test_fault_list_200(client):
    r = client.get("/api/v1/can/faults")
    assert r.status_code == 200


def test_fault_list_has_rules(client):
    data = client.get("/api/v1/can/faults").get_json()
    assert "rules" in data
    assert "stats" in data
    assert "count" in data


def test_fault_list_empty_initially(client):
    data = client.get("/api/v1/can/faults").get_json()
    assert data["count"] == 0


# ── 97.2 POST /can/faults/batch ──────────────────────────────────────────────

def test_fault_batch_200(client):
    r = client.post("/api/v1/can/faults/batch",
                    json=[{"action": "drop", "probability": 1.0}])
    assert r.status_code == 200


def test_fault_batch_adds_rules(client):
    client.post("/api/v1/can/faults/batch",
                json=[{"action": "drop", "probability": 0.5},
                      {"action": "delay", "delay_ms": 10}])
    data = client.get("/api/v1/can/faults").get_json()
    assert data["count"] == 2


def test_fault_batch_not_list_400(client):
    r = client.post("/api/v1/can/faults/batch", json={"action": "drop"})
    assert r.status_code == 400


def test_fault_batch_invalid_action_400(client):
    r = client.post("/api/v1/can/faults/batch", json=[{"action": "explode"}])
    assert r.status_code == 400


# ── 97.3 POST /can/faults/schedule ───────────────────────────────────────────

def test_fault_schedule_200(client):
    r = client.post("/api/v1/can/faults/schedule",
                    json={"action": "dropout", "start_after_s": 0, "duration_s": 1})
    assert r.status_code == 200


def test_fault_schedule_has_scheduled(client):
    data = client.post("/api/v1/can/faults/schedule",
                       json={"action": "dropout", "start_after_s": 0.5,
                             "duration_s": 2}).get_json()
    assert data["scheduled"] is True
    assert data["duration_s"] == 2


# ── 97.4 GET /can/faults/history ─────────────────────────────────────────────

def test_fault_history_200(client):
    r = client.get("/api/v1/can/faults/history")
    assert r.status_code == 200
    assert "events" in r.get_json()
