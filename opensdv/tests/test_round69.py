"""Round 69: recording checkpoints — POST /can/recording/checkpoint and GET /can/recording/checkpoints."""
import time
import pytest
from opensdv.core.recording import SignalRecorder


# ── 69.1 SignalRecorder.add_checkpoint unit tests ────────────────────────────

def test_add_checkpoint_returns_dict():
    rec = SignalRecorder()
    cp = rec.add_checkpoint("engine_start")
    assert cp["label"] == "engine_start"
    assert "t" in cp


def test_add_checkpoint_timestamp_is_recent():
    rec = SignalRecorder()
    before = time.time()
    cp = rec.add_checkpoint("mark")
    assert cp["t"] >= before


def test_add_checkpoint_empty_label_raises():
    rec = SignalRecorder()
    with pytest.raises(ValueError, match="label"):
        rec.add_checkpoint("")


def test_get_checkpoints_returns_list():
    rec = SignalRecorder()
    rec.add_checkpoint("a")
    rec.add_checkpoint("b")
    cps = rec.get_checkpoints()
    assert len(cps) == 2
    assert cps[0]["label"] == "a"
    assert cps[1]["label"] == "b"


def test_checkpoints_cleared_on_start():
    rec = SignalRecorder()
    rec.add_checkpoint("old")
    rec.start()
    assert rec.get_checkpoints() == []


def test_checkpoints_preserved_after_stop():
    rec = SignalRecorder()
    rec.start()
    rec.add_checkpoint("running")
    rec.stop()
    assert len(rec.get_checkpoints()) == 1


# ── 69.2 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_post_checkpoint_201(client):
    r = client.post("/api/v1/can/recording/checkpoint", json={"label": "test_start"})
    assert r.status_code == 201


def test_post_checkpoint_returns_label(client):
    r = client.post("/api/v1/can/recording/checkpoint", json={"label": "my_mark"})
    data = r.get_json()
    assert data["label"] == "my_mark"
    assert "t" in data


def test_post_checkpoint_empty_label_400(client):
    r = client.post("/api/v1/can/recording/checkpoint", json={"label": ""})
    assert r.status_code == 400


def test_post_checkpoint_missing_label_400(client):
    r = client.post("/api/v1/can/recording/checkpoint", json={})
    assert r.status_code == 400


def test_get_checkpoints_200(client):
    r = client.get("/api/v1/can/recording/checkpoints")
    assert r.status_code == 200
    assert "checkpoints" in r.get_json()


def test_get_checkpoints_includes_posted(client):
    import opensdv.runtime as rt
    rt.recording._checkpoints.clear()
    client.post("/api/v1/can/recording/checkpoint", json={"label": "cp_1"})
    client.post("/api/v1/can/recording/checkpoint", json={"label": "cp_2"})
    r = client.get("/api/v1/can/recording/checkpoints")
    labels = [cp["label"] for cp in r.get_json()["checkpoints"]]
    assert "cp_1" in labels
    assert "cp_2" in labels


def test_checkpoints_cleared_on_recording_start(client):
    import opensdv.runtime as rt
    client.post("/api/v1/can/recording/checkpoint", json={"label": "before"})
    client.post("/api/v1/can/recording/start", json={})
    r = client.get("/api/v1/can/recording/checkpoints")
    assert r.get_json()["checkpoints"] == []
