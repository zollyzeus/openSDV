"""Round 49: synthetic CAN traffic profiles — TrafficProfileStore, REST CRUD, start/stop/status."""
import time
import pytest
from opensdv.core.traffic_profiles import TrafficProfileStore


# ── 49.1 TrafficProfileStore validation ──────────────────────────────────────

def test_add_returns_profile():
    store = TrafficProfileStore()
    p = store.add({"id": "0x100", "data": "DEADBEEF", "rate_fps": 10})
    assert p["profile_id"].startswith("tp_")
    assert p["id"] == "0x100"
    assert p["rate_fps"] == 10.0


def test_add_missing_id_raises():
    with pytest.raises(ValueError, match="id"):
        TrafficProfileStore().add({"data": "AA", "rate_fps": 1})


def test_add_missing_data_raises():
    with pytest.raises(ValueError, match="data"):
        TrafficProfileStore().add({"id": "0x1", "rate_fps": 1})


def test_add_missing_rate_raises():
    with pytest.raises(ValueError, match="rate_fps"):
        TrafficProfileStore().add({"id": "0x1", "data": "AA"})


def test_add_invalid_hex_id_raises():
    with pytest.raises(ValueError):
        TrafficProfileStore().add({"id": "nothex", "data": "AA", "rate_fps": 1})


def test_add_id_out_of_range_raises():
    with pytest.raises(ValueError):
        TrafficProfileStore().add({"id": "0x20000000", "data": "AA", "rate_fps": 1})


def test_add_invalid_data_hex_raises():
    with pytest.raises(ValueError):
        TrafficProfileStore().add({"id": "0x1", "data": "ZZ", "rate_fps": 1})


def test_add_data_too_long_raises():
    with pytest.raises(ValueError):
        TrafficProfileStore().add({"id": "0x1", "data": "AA" * 65, "rate_fps": 1})


def test_add_zero_rate_raises():
    with pytest.raises(ValueError):
        TrafficProfileStore().add({"id": "0x1", "data": "AA", "rate_fps": 0})


def test_add_negative_rate_raises():
    with pytest.raises(ValueError):
        TrafficProfileStore().add({"id": "0x1", "data": "AA", "rate_fps": -1})


def test_add_negative_duration_raises():
    with pytest.raises(ValueError):
        TrafficProfileStore().add({"id": "0x1", "data": "AA", "rate_fps": 1, "duration_s": -1})


def test_list_all_empty():
    assert TrafficProfileStore().list_all() == []


def test_list_all_returns_added():
    store = TrafficProfileStore()
    store.add({"id": "0x1", "data": "AA", "rate_fps": 10})
    store.add({"id": "0x2", "data": "BB", "rate_fps": 20})
    assert len(store.list_all()) == 2


def test_remove_existing():
    store = TrafficProfileStore()
    p = store.add({"id": "0x1", "data": "AA", "rate_fps": 10})
    assert store.remove(p["profile_id"]) is True
    assert store.list_all() == []


def test_remove_missing():
    assert TrafficProfileStore().remove("tp_bad") is False


# ── 49.2 runner lifecycle ─────────────────────────────────────────────────────

class _FakeChannels:
    def __init__(self):
        self.dispatched = []

    def dispatch(self, entry):
        self.dispatched.append(entry)


def test_runner_injects_frames():
    store = TrafficProfileStore()
    ch = _FakeChannels()
    store.add({"id": "0x10", "data": "DEADBEEF", "rate_fps": 100, "duration_s": 0.1},
              channels=ch)
    time.sleep(0.2)
    assert len(ch.dispatched) >= 5


def test_runner_stops_after_duration():
    store = TrafficProfileStore()
    ch = _FakeChannels()
    p = store.add({"id": "0x11", "data": "AA", "rate_fps": 50, "duration_s": 0.1},
                  channels=ch)
    time.sleep(0.3)
    count_after = len(ch.dispatched)
    time.sleep(0.2)
    assert len(ch.dispatched) == count_after  # no more frames after duration


def test_status_running():
    store = TrafficProfileStore()
    ch = _FakeChannels()
    p = store.add({"id": "0x12", "data": "AA", "rate_fps": 100, "duration_s": 5},
                  channels=ch)
    time.sleep(0.05)
    st = store.status(p["profile_id"])
    assert st["state"] == "running"
    store.stop(p["profile_id"])


def test_status_stopped_after_stop():
    store = TrafficProfileStore()
    ch = _FakeChannels()
    p = store.add({"id": "0x13", "data": "AA", "rate_fps": 100, "duration_s": 10},
                  channels=ch)
    store.stop(p["profile_id"])
    time.sleep(0.05)
    st = store.status(p["profile_id"])
    assert st["state"] == "stopped"


def test_status_unknown_returns_none():
    assert TrafficProfileStore().status("tp_bad") is None


# ── 49.3 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _clear(client):
    import opensdv.runtime as rt
    for p in rt.traffic_profiles.list_all():
        rt.traffic_profiles.remove(p["profile_id"])


def test_list_profiles_empty(client):
    _clear(client)
    r = client.get("/api/v1/can/traffic")
    assert r.status_code == 200
    assert r.get_json()["profiles"] == []


def test_create_profile(client):
    _clear(client)
    r = client.post("/api/v1/can/traffic",
                    json={"id": "0x200", "data": "CAFEBABE", "rate_fps": 10})
    assert r.status_code == 201
    body = r.get_json()
    assert body["profile"]["profile_id"].startswith("tp_")


def test_create_profile_bad_request(client):
    r = client.post("/api/v1/can/traffic",
                    json={"id": "0x1", "data": "AA"})  # missing rate_fps
    assert r.status_code == 400


def test_get_profile(client):
    _clear(client)
    create_r = client.post("/api/v1/can/traffic",
                           json={"id": "0x201", "data": "AA", "rate_fps": 5})
    pid = create_r.get_json()["profile"]["profile_id"]
    r = client.get(f"/api/v1/can/traffic/{pid}")
    assert r.status_code == 200
    body = r.get_json()
    assert "profile" in body
    assert "status" in body


def test_get_profile_not_found(client):
    r = client.get("/api/v1/can/traffic/tp_bad")
    assert r.status_code == 404


def test_delete_profile(client):
    _clear(client)
    create_r = client.post("/api/v1/can/traffic",
                           json={"id": "0x202", "data": "BB", "rate_fps": 5})
    pid = create_r.get_json()["profile"]["profile_id"]
    r = client.delete(f"/api/v1/can/traffic/{pid}")
    assert r.status_code == 204


def test_delete_profile_not_found(client):
    r = client.delete("/api/v1/can/traffic/tp_bad")
    assert r.status_code == 404


def test_profile_status_endpoint(client):
    _clear(client)
    create_r = client.post("/api/v1/can/traffic",
                           json={"id": "0x203", "data": "CC", "rate_fps": 5})
    pid = create_r.get_json()["profile"]["profile_id"]
    r = client.get(f"/api/v1/can/traffic/{pid}/status")
    assert r.status_code == 200
    body = r.get_json()
    assert "state" in body
    assert "sent" in body


def test_profile_status_not_found(client):
    r = client.get("/api/v1/can/traffic/tp_bad/status")
    assert r.status_code == 404


def test_stop_profile(client):
    _clear(client)
    create_r = client.post("/api/v1/can/traffic",
                           json={"id": "0x204", "data": "DD", "rate_fps": 100, "duration_s": 60})
    pid = create_r.get_json()["profile"]["profile_id"]
    r = client.post(f"/api/v1/can/traffic/{pid}/stop")
    assert r.status_code == 200


def test_start_profile(client):
    _clear(client)
    create_r = client.post("/api/v1/can/traffic",
                           json={"id": "0x205", "data": "EE", "rate_fps": 10, "duration_s": 60})
    pid = create_r.get_json()["profile"]["profile_id"]
    # stop then restart
    client.post(f"/api/v1/can/traffic/{pid}/stop")
    time.sleep(0.05)
    r = client.post(f"/api/v1/can/traffic/{pid}/start")
    assert r.status_code == 200


def test_list_shows_created_profile(client):
    _clear(client)
    client.post("/api/v1/can/traffic",
                json={"id": "0x206", "data": "FF", "rate_fps": 1})
    r = client.get("/api/v1/can/traffic")
    ids = [p["id"] for p in r.get_json()["profiles"]]
    assert "0x206" in ids
