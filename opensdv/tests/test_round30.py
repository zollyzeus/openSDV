"""Round 30: stimulus generator — scripted CAN injection sequences."""
import time

import pytest

from opensdv.core.stimulus import _parse_steps, StimulusJob, StimulusRegistry


# ---- helpers ----------------------------------------------------------------

class _FakeTrace:
    def __init__(self):
        self.received = []

    def add(self, can_id, data, **kw):
        self.received.append((can_id, bytes(data)))


_STEPS = [
    {"delay_ms": 0, "id": "0x100", "data": "0102"},
    {"delay_ms": 0, "id": "0x200", "data": "AABB"},
]


# ---- 30.1 _parse_steps validation -------------------------------------------

def test_parse_steps_basic():
    steps = _parse_steps(_STEPS)
    assert len(steps) == 2
    delay, can_id, data = steps[0]
    assert can_id == 0x100
    assert data == bytes([1, 2])
    assert delay == 0.0


def test_parse_steps_delay_converted_to_seconds():
    steps = _parse_steps([{"delay_ms": 100, "id": "0x100", "data": "00"}])
    assert abs(steps[0][0] - 0.1) < 1e-9


def test_parse_steps_empty_list_raises():
    with pytest.raises(ValueError, match="non-empty"):
        _parse_steps([])


def test_parse_steps_missing_id_raises():
    with pytest.raises(ValueError):
        _parse_steps([{"delay_ms": 0, "data": "00"}])


def test_parse_steps_bad_hex_raises():
    with pytest.raises(ValueError):
        _parse_steps([{"delay_ms": 0, "id": "0x100", "data": "ZZZZ"}])


def test_parse_steps_data_too_long_raises():
    with pytest.raises(ValueError, match="too long"):
        _parse_steps([{"delay_ms": 0, "id": "0x100", "data": "AA" * 65}])


# ---- 30.2 StimulusJob one-shot ----------------------------------------------

def test_stimulus_job_one_shot_injects_all_frames():
    fake = _FakeTrace()
    import uuid
    steps = [(0.0, 0x100, bytes([0xAA])), (0.0, 0x200, bytes([0xBB]))]
    job = StimulusJob(uuid.uuid4().hex, steps, fake, loop=False)
    job.start()
    job._thread.join(timeout=3)
    assert job.status == "done"
    assert job.frames_sent == 2
    assert job.runs_completed == 1
    assert [r[0] for r in fake.received] == [0x100, 0x200]


def test_stimulus_job_stop():
    fake = _FakeTrace()
    import uuid
    steps = [(0.05, 0x100 + i, bytes([i])) for i in range(20)]
    job = StimulusJob(uuid.uuid4().hex, steps, fake, loop=True)
    job.start()
    time.sleep(0.1)
    job.stop()
    job._thread.join(timeout=2)
    assert job.status == "stopped"
    assert job.frames_sent < 20


# ---- 30.3 StimulusRegistry --------------------------------------------------

def test_registry_create_and_get():
    fake = _FakeTrace()
    reg = StimulusRegistry()
    job = reg.create(_STEPS, fake, loop=False, name="test")
    job._thread.join(timeout=3)
    assert job.status == "done"
    assert reg.get(job.id) is job


def test_registry_stop_removes_job():
    fake = _FakeTrace()
    reg = StimulusRegistry()
    job = reg.create([{"delay_ms": 50, "id": "0x100", "data": "00"}] * 10, fake, loop=True)
    assert reg.stop(job.id) is True
    assert reg.get(job.id) is None


def test_registry_list_all():
    fake = _FakeTrace()
    reg = StimulusRegistry()
    reg.create(_STEPS, fake, loop=False)
    reg.create(_STEPS, fake, loop=False)
    assert len(reg.list_all()) == 2


def test_registry_describe_fields():
    fake = _FakeTrace()
    reg = StimulusRegistry()
    job = reg.create(_STEPS, fake, loop=False, name="my-stim")
    job._thread.join(timeout=3)
    d = job.describe()
    assert d["name"] == "my-stim"
    assert d["total_steps"] == 2
    assert d["loop"] is False


# ---- 30.4 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_list_stimuli_empty(client):
    r = client.get("/api/v1/can/stimulus")
    assert r.status_code == 200
    assert "stimuli" in r.get_json()


def test_create_stimulus(client):
    r = client.post("/api/v1/can/stimulus", json={"steps": _STEPS, "loop": False, "name": "t30"})
    assert r.status_code == 201
    body = r.get_json()
    assert body["total_steps"] == 2
    assert body["name"] == "t30"
    assert body["loop"] is False


def test_get_stimulus_by_id(client):
    r = client.post("/api/v1/can/stimulus", json={"steps": _STEPS})
    jid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/can/stimulus/{jid}")
    assert r2.status_code == 200
    assert r2.get_json()["id"] == jid


def test_delete_stimulus(client):
    r = client.post("/api/v1/can/stimulus", json={"steps": _STEPS, "loop": True})
    jid = r.get_json()["id"]
    r2 = client.delete(f"/api/v1/can/stimulus/{jid}")
    assert r2.status_code == 200
    assert r2.get_json()["deleted"] == jid


def test_create_stimulus_empty_steps(client):
    r = client.post("/api/v1/can/stimulus", json={"steps": []})
    assert r.status_code == 400


def test_create_stimulus_invalid_step(client):
    r = client.post("/api/v1/can/stimulus", json={"steps": [{"delay_ms": 0}]})
    assert r.status_code == 400


def test_get_stimulus_not_found(client):
    r = client.get("/api/v1/can/stimulus/doesnotexist")
    assert r.status_code == 404
