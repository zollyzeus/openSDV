"""Round 35: signal alert rules — threshold (min/max) and stale detection."""
import time
import pytest

from opensdv.core.alerts import AlertStore, _validate


# ---- 35.1 rule validation ---------------------------------------------------

def test_validate_min_only():
    r = _validate({"signal": "RPM", "min": 0.0})
    assert r["min"] == 0.0
    assert r["max"] is None
    assert r["stale_s"] is None


def test_validate_max_only():
    r = _validate({"signal": "RPM", "max": 8000.0})
    assert r["max"] == 8000.0


def test_validate_stale_only():
    r = _validate({"signal": "SPEED", "stale_s": 2.5})
    assert r["stale_s"] == 2.5


def test_validate_requires_signal():
    with pytest.raises(ValueError, match="signal"):
        _validate({"min": 0})


def test_validate_requires_at_least_one_condition():
    with pytest.raises(ValueError, match="at least one"):
        _validate({"signal": "RPM"})


def test_validate_max_less_than_min_rejected():
    with pytest.raises(ValueError, match="max"):
        _validate({"signal": "RPM", "min": 100.0, "max": 50.0})


def test_validate_stale_nonpositive_rejected():
    with pytest.raises(ValueError, match="stale_s"):
        _validate({"signal": "RPM", "stale_s": 0.0})


def test_validate_enabled_defaults_true():
    r = _validate({"signal": "RPM", "min": 0})
    assert r["enabled"] is True


# ---- 35.2 AlertStore CRUD ---------------------------------------------------

def test_add_returns_rule_with_id():
    store = AlertStore()
    rule = store.add({"signal": "RPM", "min": 0.0})
    assert "id" in rule
    assert rule["signal"] == "RPM"


def test_list_rules_empty():
    assert AlertStore().list_rules() == []


def test_list_rules_after_add():
    store = AlertStore()
    store.add({"signal": "RPM", "min": 0.0})
    store.add({"signal": "SPEED", "max": 200.0})
    assert len(store.list_rules()) == 2


def test_remove_known_rule():
    store = AlertStore()
    rule = store.add({"signal": "RPM", "min": 0.0})
    assert store.remove(rule["id"]) is True
    assert store.list_rules() == []


def test_remove_unknown_rule():
    assert AlertStore().remove("nope") is False


# ---- 35.3 threshold alert firing --------------------------------------------

def test_low_alert_fires_below_min():
    fired = []
    store = AlertStore()
    store.add({"signal": "RPM", "min": 500.0})

    import opensdv.core.events as events
    original = events.emit
    events.emit = lambda ev, p: fired.append((ev, p)) if ev == "alert" else None

    try:
        store.check("RPM", 400.0, time.time())
        assert any(e[1]["kind"] == "low" for e in fired)
    finally:
        events.emit = original


def test_high_alert_fires_above_max():
    fired = []
    store = AlertStore()
    store.add({"signal": "RPM", "max": 6000.0})

    import opensdv.core.events as events
    original = events.emit
    events.emit = lambda ev, p: fired.append((ev, p)) if ev == "alert" else None

    try:
        store.check("RPM", 7000.0, time.time())
        assert any(e[1]["kind"] == "high" for e in fired)
    finally:
        events.emit = original


def test_no_alert_within_range():
    fired = []
    store = AlertStore()
    store.add({"signal": "RPM", "min": 500.0, "max": 6000.0})

    import opensdv.core.events as events
    original = events.emit
    events.emit = lambda ev, p: fired.append((ev, p)) if ev == "alert" else None

    try:
        store.check("RPM", 3000.0, time.time())
        assert fired == []
    finally:
        events.emit = original


def test_alert_fires_only_once_while_active():
    """Second check while still below min should not re-fire."""
    fired = []
    store = AlertStore()
    store.add({"signal": "RPM", "min": 500.0})

    import opensdv.core.events as events
    original = events.emit
    events.emit = lambda ev, p: fired.append((ev, p)) if ev == "alert" else None

    try:
        store.check("RPM", 100.0, time.time())
        store.check("RPM", 200.0, time.time())
        assert len(fired) == 1
    finally:
        events.emit = original


def test_alert_clears_when_back_in_range():
    store = AlertStore()
    store.add({"signal": "RPM", "min": 500.0})

    import opensdv.core.events as events
    original = events.emit
    events.emit = lambda *a: None

    try:
        store.check("RPM", 100.0, time.time())
        assert len(store.get_active()) == 1
        store.check("RPM", 600.0, time.time())
        assert len(store.get_active()) == 0
    finally:
        events.emit = original


def test_disabled_rule_does_not_fire():
    fired = []
    store = AlertStore()
    store.add({"signal": "RPM", "min": 500.0, "enabled": False})

    import opensdv.core.events as events
    original = events.emit
    events.emit = lambda ev, p: fired.append(p) if ev == "alert" else None

    try:
        store.check("RPM", 0.0, time.time())
        assert fired == []
    finally:
        events.emit = original


def test_get_active_empty_initially():
    assert AlertStore().get_active() == []


def test_get_active_shows_fired_alert():
    store = AlertStore()
    store.add({"signal": "V", "max": 10.0})

    import opensdv.core.events as events
    original = events.emit
    events.emit = lambda *a: None

    try:
        store.check("V", 20.0, time.time())
        active = store.get_active()
        assert len(active) == 1
        assert active[0]["signal"] == "V"
        assert active[0]["kind"] == "high"
    finally:
        events.emit = original


# ---- 35.4 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_get_rules_empty(client):
    r = client.get("/api/v1/can/alerts/rules")
    assert r.status_code == 200
    assert r.get_json()["rules"] == []


def test_add_rule(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "min": 0.0, "max": 8000.0})
    assert r.status_code == 201
    body = r.get_json()
    assert body["signal"] == "RPM"
    assert "id" in body


def test_add_rule_invalid(client):
    r = client.post("/api/v1/can/alerts/rules", json={"signal": "RPM"})
    assert r.status_code == 400


def test_add_rule_missing_signal(client):
    r = client.post("/api/v1/can/alerts/rules", json={"min": 0.0})
    assert r.status_code == 400


def test_delete_rule(client):
    add = client.post("/api/v1/can/alerts/rules",
                      json={"signal": "RPM", "min": 0.0})
    rule_id = add.get_json()["id"]
    r = client.delete(f"/api/v1/can/alerts/rules/{rule_id}")
    assert r.status_code == 204


def test_delete_unknown_rule(client):
    r = client.delete("/api/v1/can/alerts/rules/badid")
    assert r.status_code == 404


def test_get_active_alerts(client):
    r = client.get("/api/v1/can/alerts/active")
    assert r.status_code == 200
    assert "alerts" in r.get_json()


def test_alerts_require_auth(client):
    from opensdv.web.app import create_app
    bare = create_app().test_client()
    r = bare.post("/api/v1/can/alerts/rules",
                  json={"signal": "RPM", "min": 0},
                  headers={"Authorization": "Bearer invalid"})
    assert r.status_code in (401, 403)
