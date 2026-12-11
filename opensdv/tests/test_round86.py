"""Round 86: Real-time scheduler REST surface."""
import time

import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 86.1 GET /can/scheduler/status ───────────────────────────────────────────

def test_scheduler_status_200(client):
    r = client.get("/api/v1/can/scheduler/status")
    assert r.status_code == 200


def test_scheduler_status_fields(client):
    data = client.get("/api/v1/can/scheduler/status").get_json()
    for f in ("running", "tick_hz", "tick_count", "tasks"):
        assert f in data, f"missing: {f}"


def test_scheduler_tasks_is_list(client):
    data = client.get("/api/v1/can/scheduler/status").get_json()
    assert isinstance(data["tasks"], list)


# ── 86.2 POST /can/scheduler/tasks ───────────────────────────────────────────

def test_scheduler_task_add_201(client):
    r = client.post("/api/v1/can/scheduler/tasks",
                    json={"name": "test_task_86", "period_ms": 100})
    assert r.status_code == 201


def test_scheduler_task_add_response(client):
    data = client.post("/api/v1/can/scheduler/tasks",
                       json={"name": "task_resp_86", "period_ms": 50}).get_json()
    assert data["name"] == "task_resp_86"
    assert data["registered"] is True


def test_scheduler_task_missing_name_400(client):
    r = client.post("/api/v1/can/scheduler/tasks", json={"period_ms": 100})
    assert r.status_code == 400


def test_scheduler_task_missing_period_400(client):
    r = client.post("/api/v1/can/scheduler/tasks", json={"name": "no_period"})
    assert r.status_code == 400


def test_scheduler_task_appears_in_status(client):
    client.post("/api/v1/can/scheduler/tasks",
                json={"name": "appear_check_86", "period_ms": 200})
    data = client.get("/api/v1/can/scheduler/status").get_json()
    names = [t["name"] for t in data["tasks"]]
    assert "appear_check_86" in names


def test_scheduler_task_callback_actually_runs(client):
    """The registered task's callback must be a real callable (it records a heartbeat
    timestamp), not the inert `lambda: None` this endpoint used to wire up."""
    client.post("/api/v1/can/scheduler/tasks",
                json={"name": "heartbeat_check_86", "period_ms": 5})
    time.sleep(0.1)
    data = client.get("/api/v1/can/scheduler/status").get_json()
    task = next(t for t in data["tasks"] if t["name"] == "heartbeat_check_86")
    assert task["runs"] > 0
    assert task["last_beat_at"] > 0


# ── 86.3 DELETE /can/scheduler/tasks/<name> ──────────────────────────────────

def test_scheduler_task_delete_204(client):
    client.post("/api/v1/can/scheduler/tasks",
                json={"name": "del_task_86", "period_ms": 100})
    r = client.delete("/api/v1/can/scheduler/tasks/del_task_86")
    assert r.status_code == 204


def test_scheduler_task_delete_removed(client):
    client.post("/api/v1/can/scheduler/tasks",
                json={"name": "gone_task_86", "period_ms": 100})
    client.delete("/api/v1/can/scheduler/tasks/gone_task_86")
    data = client.get("/api/v1/can/scheduler/status").get_json()
    names = [t["name"] for t in data["tasks"]]
    assert "gone_task_86" not in names


# ── 86.4 POST /can/scheduler/start and stop ──────────────────────────────────

def test_scheduler_start_200(client):
    r = client.post("/api/v1/can/scheduler/start")
    assert r.status_code == 200
    assert r.get_json()["running"] is True


def test_scheduler_stop_200(client):
    client.post("/api/v1/can/scheduler/start")
    r = client.post("/api/v1/can/scheduler/stop")
    assert r.status_code == 200
    assert r.get_json()["running"] is False
