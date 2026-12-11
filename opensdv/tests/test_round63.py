"""Round 63: alert acknowledgement — POST /can/alerts/active/<rule_id>/ack."""
import time
import pytest
from opensdv.core.alerts import AlertStore


# ── 63.1 AlertStore.ack unit tests ───────────────────────────────────────────

def _firing_store():
    """Return a store with one active alert."""
    store = AlertStore()
    rule = store.add({"signal": "RPM", "max": 100.0})
    store.check("RPM", 9999.0, time.time())
    return store, rule


def test_ack_active_alert_returns_true():
    store, rule = _firing_store()
    assert store.ack(rule["id"]) is True


def test_ack_sets_acked_field():
    store, rule = _firing_store()
    store.ack(rule["id"])
    active = store.get_active()
    entry = next(a for a in active if a["rule_id"] == rule["id"])
    assert entry["acked"] is True


def test_ack_sets_acked_at_field():
    store, rule = _firing_store()
    store.ack(rule["id"])
    active = store.get_active()
    entry = next(a for a in active if a["rule_id"] == rule["id"])
    assert "acked_at" in entry
    assert entry["acked_at"] <= time.time()


def test_ack_alert_stays_active():
    """Acking does not remove the alert from the active set."""
    store, rule = _firing_store()
    store.ack(rule["id"])
    assert any(a["rule_id"] == rule["id"] for a in store.get_active())


def test_ack_non_active_alert_returns_false():
    store = AlertStore()
    rule = store.add({"signal": "RPM", "max": 100.0})
    # Never fired — not active
    assert store.ack(rule["id"]) is False


def test_ack_unknown_rule_returns_false():
    store = AlertStore()
    assert store.ack("bad_id") is False


def test_ack_cleared_alert_returns_false():
    """After condition clears (value in range), alert is no longer active."""
    store, rule = _firing_store()
    store.check("RPM", 50.0, time.time())  # clears the alert
    assert store.ack(rule["id"]) is False


def test_retrigger_after_ack_has_no_acked_field():
    """After clear + retrigger, the new active entry has no acked field."""
    store, rule = _firing_store()
    store.ack(rule["id"])
    store.check("RPM", 50.0, time.time())   # clears
    store.check("RPM", 9999.0, time.time()) # re-fires
    active = store.get_active()
    entry = next(a for a in active if a["rule_id"] == rule["id"])
    assert "acked" not in entry


# ── 63.2 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _add_and_fire(client, signal="ACK_T", max_val=100.0):
    import opensdv.runtime as rt
    rule = rt.alerts.add({"signal": signal, "max": max_val})
    rt.alerts.check(signal, 9999.0, time.time())
    return rule["id"]


def test_ack_alert_200(client):
    rid = _add_and_fire(client)
    r = client.post(f"/api/v1/can/alerts/active/{rid}/ack")
    assert r.status_code == 200


def test_ack_alert_response_body(client):
    rid = _add_and_fire(client)
    r = client.post(f"/api/v1/can/alerts/active/{rid}/ack")
    data = r.get_json()
    assert data["rule_id"] == rid
    assert data["acked"] is True


def test_ack_alert_visible_in_active(client):
    import opensdv.runtime as rt
    rid = _add_and_fire(client)
    client.post(f"/api/v1/can/alerts/active/{rid}/ack")
    r = client.get("/api/v1/can/alerts/active")
    active = r.get_json()["alerts"]
    entry = next((a for a in active if a["rule_id"] == rid), None)
    assert entry is not None
    assert entry.get("acked") is True


def test_ack_not_active_404(client):
    import opensdv.runtime as rt
    rule = rt.alerts.add({"signal": "ACK_NEVER", "max": 100.0})
    r = client.post(f"/api/v1/can/alerts/active/{rule['id']}/ack")
    assert r.status_code == 404


def test_ack_unknown_rule_404(client):
    r = client.post("/api/v1/can/alerts/active/bad_id/ack")
    assert r.status_code == 404
