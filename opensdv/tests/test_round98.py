"""Round 98: Stimulus improvements (detail, pause/resume, ramp)."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _create_stimulus(client):
    r = client.post("/api/v1/can/stimulus",
                    json={"steps": [{"id": "0x100", "data": "DEADBEEF", "delay_ms": 0}],
                          "name": "stim_98"})
    assert r.status_code == 201
    return r.get_json()["id"]


# ── 98.1 GET /can/stimulus/<id> ──────────────────────────────────────────────

def test_stimulus_detail_200(client):
    job_id = _create_stimulus(client)
    r = client.get(f"/api/v1/can/stimulus/{job_id}")
    assert r.status_code == 200


def test_stimulus_detail_fields(client):
    job_id = _create_stimulus(client)
    data = client.get(f"/api/v1/can/stimulus/{job_id}").get_json()
    for f in ("id", "name", "status", "frames_sent"):
        assert f in data, f"missing: {f}"


def test_stimulus_detail_404(client):
    r = client.get("/api/v1/can/stimulus/no_such_job_98")
    assert r.status_code == 404


# ── 98.2 POST /can/stimulus/<id>/pause ───────────────────────────────────────

def test_stimulus_pause_200(client):
    job_id = _create_stimulus(client)
    r = client.post(f"/api/v1/can/stimulus/{job_id}/pause")
    assert r.status_code == 200


def test_stimulus_pause_changes_status(client):
    job_id = _create_stimulus(client)
    data = client.post(f"/api/v1/can/stimulus/{job_id}/pause").get_json()
    assert data["status"] in ("paused", "done", "stopped")


def test_stimulus_pause_404(client):
    r = client.post("/api/v1/can/stimulus/no_such/pause")
    assert r.status_code == 404


# ── 98.3 POST /can/stimulus/<id>/resume ──────────────────────────────────────

def test_stimulus_resume_200(client):
    job_id = _create_stimulus(client)
    client.post(f"/api/v1/can/stimulus/{job_id}/pause")
    r = client.post(f"/api/v1/can/stimulus/{job_id}/resume")
    assert r.status_code == 200


def test_stimulus_resume_404(client):
    r = client.post("/api/v1/can/stimulus/no_such/resume")
    assert r.status_code == 404


# ── 98.4 POST /can/stimulus/ramp ─────────────────────────────────────────────

def test_stimulus_ramp_201(client):
    r = client.post("/api/v1/can/stimulus/ramp",
                    json={"can_id": "0x100", "from_value": 0, "to_value": 255,
                          "steps": 5, "period_ms": 10})
    assert r.status_code == 201


def test_stimulus_ramp_has_id(client):
    data = client.post("/api/v1/can/stimulus/ramp",
                       json={"can_id": "0x200", "from_value": 0, "to_value": 100,
                             "steps": 4, "period_ms": 10}).get_json()
    assert "id" in data


def test_stimulus_ramp_min_steps_400(client):
    r = client.post("/api/v1/can/stimulus/ramp",
                    json={"can_id": "0x300", "from_value": 0, "to_value": 255,
                          "steps": 1, "period_ms": 10})
    assert r.status_code == 400
