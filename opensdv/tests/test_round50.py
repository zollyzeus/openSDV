"""Round 50: alert history log — AlertStore.get_history, GET /can/alerts/history."""
import time
import pytest
from opensdv.core.alerts import AlertStore


# ── helpers ───────────────────────────────────────────────────────────────────

def _fire(store, signal="RPM", value=9999.0, rule_min=None, rule_max=100.0):
    rule = store.add({"signal": signal, "max": rule_max})
    store.check(signal, value, time.time())
    return rule


# ── 50.1 AlertStore.get_history ───────────────────────────────────────────────

def test_history_empty_initially():
    store = AlertStore()
    assert store.get_history() == []


def test_history_records_fired_event():
    store = AlertStore()
    _fire(store)
    h = store.get_history()
    assert len(h) == 1
    assert h[0]["kind"] == "high"


def test_history_newest_first():
    store = AlertStore()
    store.add({"signal": "X", "max": 10.0})
    store.add({"signal": "Y", "max": 10.0})
    store.check("X", 99.0, time.time())
    time.sleep(0.01)
    store.check("Y", 99.0, time.time())
    h = store.get_history()
    assert h[0]["signal"] == "Y"
    assert h[1]["signal"] == "X"


def test_history_limit_respected():
    store = AlertStore()
    for i in range(10):
        r = store.add({"signal": f"SIG{i}", "max": 1.0})
        store.check(f"SIG{i}", 999.0, time.time())
    assert len(store.get_history(limit=3)) == 3


def test_history_default_limit_100():
    store = AlertStore()
    for i in range(120):
        store.add({"signal": f"S{i}", "max": 1.0})
        store.check(f"S{i}", 999.0, time.time())
    assert len(store.get_history()) == 100


def test_history_max_500_entries():
    store = AlertStore()
    for i in range(600):
        store.add({"signal": f"T{i}", "max": 1.0})
        store.check(f"T{i}", 999.0, time.time())
    # deque capped at 500; limit > 500 returns 500
    assert len(store.get_history(limit=600)) == 500


def test_history_event_shape():
    store = AlertStore()
    _fire(store, signal="VOLT", value=99.0, rule_max=10.0)
    evt = store.get_history()[0]
    assert "rule_id" in evt
    assert "signal" in evt
    assert "kind" in evt
    assert "value" in evt
    assert "threshold" in evt
    assert "time" in evt


def test_history_not_affected_by_clear_active():
    """History persists even after the active alert clears."""
    store = AlertStore()
    rule = store.add({"signal": "V", "max": 5.0})
    store.check("V", 10.0, time.time())
    store.check("V", 1.0, time.time())  # clears active
    assert len(store.get_active()) == 0
    assert len(store.get_history()) == 1  # history kept


def test_history_does_not_record_non_firing():
    """A value within bounds must not add to history."""
    store = AlertStore()
    store.add({"signal": "W", "max": 100.0})
    store.check("W", 50.0, time.time())
    assert store.get_history() == []


# ── 50.2 REST: GET /can/alerts/history ───────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed_alert(store):
    store._history.clear()
    rule = store.add({"signal": "REST_H", "max": 1.0})
    store.check("REST_H", 999.0, time.time())
    return rule


def test_history_endpoint_200(client):
    import opensdv.runtime as rt
    _seed_alert(rt.alerts)
    r = client.get("/api/v1/can/alerts/history")
    assert r.status_code == 200


def test_history_endpoint_shape(client):
    import opensdv.runtime as rt
    _seed_alert(rt.alerts)
    r = client.get("/api/v1/can/alerts/history")
    body = r.get_json()
    assert "alerts" in body
    assert isinstance(body["alerts"], list)


def test_history_endpoint_returns_events(client):
    import opensdv.runtime as rt
    _seed_alert(rt.alerts)
    r = client.get("/api/v1/can/alerts/history")
    assert len(r.get_json()["alerts"]) >= 1


def test_history_endpoint_limit_param(client):
    import opensdv.runtime as rt
    rt.alerts._history.clear()
    for i in range(10):
        rt.alerts.add({"signal": f"LIM{i}", "max": 1.0})
        rt.alerts.check(f"LIM{i}", 999.0, time.time())
    r = client.get("/api/v1/can/alerts/history?limit=3")
    assert len(r.get_json()["alerts"]) == 3


def test_history_endpoint_bad_limit(client):
    r = client.get("/api/v1/can/alerts/history?limit=abc")
    assert r.status_code == 400


def test_history_endpoint_zero_limit(client):
    r = client.get("/api/v1/can/alerts/history?limit=0")
    assert r.status_code == 400


def test_history_endpoint_empty(client):
    import opensdv.runtime as rt
    rt.alerts._history.clear()
    r = client.get("/api/v1/can/alerts/history")
    assert r.status_code == 200
    assert r.get_json()["alerts"] == []
