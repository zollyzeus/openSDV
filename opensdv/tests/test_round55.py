"""Round 55: bulk signal force/release — GET/POST/DELETE /can/signals/force."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _clear_force(rt):
    for name in list(rt.signals.forced_values().keys()):
        rt.signals.release(name)


# ── 55.1 GET /can/signals/force ───────────────────────────────────────────────

def test_list_forced_200(client):
    r = client.get("/api/v1/can/signals/force")
    assert r.status_code == 200


def test_list_forced_shape(client):
    r = client.get("/api/v1/can/signals/force")
    body = r.get_json()
    assert "forced" in body
    assert isinstance(body["forced"], dict)


def test_list_forced_shows_forced_signal(client):
    import opensdv.runtime as rt
    _clear_force(rt)
    rt.signals.force("BULK_T1", 42.0)
    r = client.get("/api/v1/can/signals/force")
    assert "BULK_T1" in r.get_json()["forced"]
    rt.signals.release("BULK_T1")


def test_list_forced_empty_when_none(client):
    import opensdv.runtime as rt
    _clear_force(rt)
    r = client.get("/api/v1/can/signals/force")
    assert r.get_json()["forced"] == {}


# ── 55.2 POST /can/signals/force ─────────────────────────────────────────────

def test_bulk_force_200(client):
    import opensdv.runtime as rt; _clear_force(rt)
    r = client.post("/api/v1/can/signals/force",
                    json={"signals": {"RPM": 3000, "SPEED": 80}})
    assert r.status_code == 200
    _clear_force(rt)


def test_bulk_force_response_shape(client):
    import opensdv.runtime as rt; _clear_force(rt)
    r = client.post("/api/v1/can/signals/force",
                    json={"signals": {"RPM": 1000}})
    body = r.get_json()
    assert "forced" in body
    assert "count" in body
    _clear_force(rt)


def test_bulk_force_count(client):
    import opensdv.runtime as rt; _clear_force(rt)
    r = client.post("/api/v1/can/signals/force",
                    json={"signals": {"A": 1, "B": 2, "C": 3}})
    assert r.get_json()["count"] == 3
    _clear_force(rt)


def test_bulk_force_applies_to_store(client):
    import opensdv.runtime as rt; _clear_force(rt)
    client.post("/api/v1/can/signals/force",
                json={"signals": {"MY_SIG": 99.5}})
    assert rt.signals.forced_values().get("MY_SIG") == pytest.approx(99.5)
    _clear_force(rt)


def test_bulk_force_missing_signals_key(client):
    r = client.post("/api/v1/can/signals/force", json={})
    assert r.status_code == 400


def test_bulk_force_empty_dict(client):
    r = client.post("/api/v1/can/signals/force", json={"signals": {}})
    assert r.status_code == 400


def test_bulk_force_non_numeric_value(client):
    r = client.post("/api/v1/can/signals/force",
                    json={"signals": {"RPM": "fast"}})
    assert r.status_code == 400


def test_bulk_force_integer_value_ok(client):
    import opensdv.runtime as rt; _clear_force(rt)
    r = client.post("/api/v1/can/signals/force",
                    json={"signals": {"RPM": 1500}})
    assert r.status_code == 200
    _clear_force(rt)


# ── 55.3 DELETE /can/signals/force ───────────────────────────────────────────

def test_release_all_200(client):
    import opensdv.runtime as rt; _clear_force(rt)
    rt.signals.force("X", 1.0)
    rt.signals.force("Y", 2.0)
    r = client.delete("/api/v1/can/signals/force")
    assert r.status_code == 200


def test_release_all_response_shape(client):
    import opensdv.runtime as rt; _clear_force(rt)
    r = client.delete("/api/v1/can/signals/force")
    body = r.get_json()
    assert "released" in body
    assert "count" in body


def test_release_all_clears_store(client):
    import opensdv.runtime as rt; _clear_force(rt)
    rt.signals.force("P", 10.0)
    rt.signals.force("Q", 20.0)
    client.delete("/api/v1/can/signals/force")
    assert rt.signals.forced_values() == {}


def test_release_all_count(client):
    import opensdv.runtime as rt; _clear_force(rt)
    rt.signals.force("P", 1.0)
    rt.signals.force("Q", 2.0)
    r = client.delete("/api/v1/can/signals/force")
    assert r.get_json()["count"] >= 2


def test_release_all_when_none_forced(client):
    import opensdv.runtime as rt; _clear_force(rt)
    r = client.delete("/api/v1/can/signals/force")
    assert r.status_code == 200
    assert r.get_json()["count"] == 0


def test_release_all_released_list(client):
    import opensdv.runtime as rt; _clear_force(rt)
    rt.signals.force("R", 5.0)
    r = client.delete("/api/v1/can/signals/force")
    assert "R" in r.get_json()["released"]


# ── 55.4 round-trip ───────────────────────────────────────────────────────────

def test_force_then_list_then_release(client):
    import opensdv.runtime as rt; _clear_force(rt)
    client.post("/api/v1/can/signals/force",
                json={"signals": {"VOLT": 12.5, "TEMP": 85.0}})
    forced = client.get("/api/v1/can/signals/force").get_json()["forced"]
    assert "VOLT" in forced and "TEMP" in forced
    client.delete("/api/v1/can/signals/force")
    assert client.get("/api/v1/can/signals/force").get_json()["forced"] == {}
