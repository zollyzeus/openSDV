"""Round 60: enable/disable toggles — PATCH /can/alerts/rules/<id> and /can/signals/derived/<id>."""
import pytest
from opensdv.core.alerts import AlertStore
from opensdv.core.derived_signals import DerivedSignalStore


# ── 60.1 AlertStore.set_enabled ───────────────────────────────────────────────

def test_set_enabled_false():
    store = AlertStore()
    rule = store.add({"signal": "RPM", "max": 100.0})
    assert store.set_enabled(rule["id"], False) is True
    rule_back = next(r for r in store.list_rules() if r["id"] == rule["id"])
    assert rule_back["enabled"] is False


def test_set_enabled_true():
    store = AlertStore()
    rule = store.add({"signal": "RPM", "max": 100.0, "enabled": False})
    store.set_enabled(rule["id"], True)
    rule_back = next(r for r in store.list_rules() if r["id"] == rule["id"])
    assert rule_back["enabled"] is True


def test_set_enabled_clears_active_when_disabled():
    import time
    store = AlertStore()
    rule = store.add({"signal": "RPM", "max": 100.0})
    store.check("RPM", 9999.0, time.time())
    assert len(store.get_active()) >= 1
    store.set_enabled(rule["id"], False)
    assert all(a["rule_id"] != rule["id"] for a in store.get_active())


def test_set_enabled_unknown_returns_false():
    store = AlertStore()
    assert store.set_enabled("bad_id", False) is False


# ── 60.2 DerivedSignalStore.set_enabled ──────────────────────────────────────

def test_derived_set_enabled_false():
    store = DerivedSignalStore()
    rule = store.add({"name": "x", "expr": "a + 1"})
    assert store.set_enabled(rule["id"], False) is True
    rule_back = next(r for r in store.list_all() if r["id"] == rule["id"])
    assert rule_back["enabled"] is False


def test_derived_set_enabled_true():
    store = DerivedSignalStore()
    rule = store.add({"name": "x", "expr": "a + 1", "enabled": False})
    store.set_enabled(rule["id"], True)
    rule_back = next(r for r in store.list_all() if r["id"] == rule["id"])
    assert rule_back["enabled"] is True


def test_derived_disabled_rule_not_evaluated():
    store = DerivedSignalStore()
    rule = store.add({"name": "y", "expr": "a * 2"})
    store.set_enabled(rule["id"], False)
    snap = {"a": {"value": 5.0, "unit": "", "message": "T", "time": 0}}
    assert "y" not in store.evaluate(snap)


def test_derived_set_enabled_unknown_returns_false():
    store = DerivedSignalStore()
    assert store.set_enabled("bad_id", False) is False


# ── 60.3 REST: PATCH /can/alerts/rules/<id> ───────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _add_alert(client, signal="PATCH_T", max_val=100.0):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": signal, "max": max_val})
    return r.get_json()["id"]


def test_patch_alert_disable_200(client):
    rid = _add_alert(client)
    r = client.patch(f"/api/v1/can/alerts/rules/{rid}", json={"enabled": False})
    assert r.status_code == 200


def test_patch_alert_disable_reflects_in_response(client):
    rid = _add_alert(client)
    r = client.patch(f"/api/v1/can/alerts/rules/{rid}", json={"enabled": False})
    assert r.get_json()["enabled"] is False


def test_patch_alert_enable_200(client):
    rid = _add_alert(client)
    client.patch(f"/api/v1/can/alerts/rules/{rid}", json={"enabled": False})
    r = client.patch(f"/api/v1/can/alerts/rules/{rid}", json={"enabled": True})
    assert r.status_code == 200
    assert r.get_json()["enabled"] is True


def test_patch_alert_not_found(client):
    r = client.patch("/api/v1/can/alerts/rules/bad_id", json={"enabled": False})
    assert r.status_code == 404


def test_patch_alert_missing_enabled_400(client):
    rid = _add_alert(client)
    r = client.patch(f"/api/v1/can/alerts/rules/{rid}", json={})
    assert r.status_code == 400


# ── 60.4 REST: PATCH /can/signals/derived/<id> ───────────────────────────────

def _add_derived(client, name="ptest", expr="a + 1"):
    import opensdv.runtime as rt
    rule = rt.derived.add({"name": name, "expr": expr})
    return rule["id"]


def test_patch_derived_disable_200(client):
    rid = _add_derived(client)
    r = client.patch(f"/api/v1/can/signals/derived/{rid}", json={"enabled": False})
    assert r.status_code == 200


def test_patch_derived_disable_reflects(client):
    rid = _add_derived(client)
    r = client.patch(f"/api/v1/can/signals/derived/{rid}", json={"enabled": False})
    assert r.get_json()["enabled"] is False


def test_patch_derived_enable_200(client):
    rid = _add_derived(client)
    client.patch(f"/api/v1/can/signals/derived/{rid}", json={"enabled": False})
    r = client.patch(f"/api/v1/can/signals/derived/{rid}", json={"enabled": True})
    assert r.status_code == 200
    assert r.get_json()["enabled"] is True


def test_patch_derived_not_found(client):
    r = client.patch("/api/v1/can/signals/derived/bad_id", json={"enabled": False})
    assert r.status_code == 404


def test_patch_derived_missing_enabled_400(client):
    rid = _add_derived(client)
    r = client.patch(f"/api/v1/can/signals/derived/{rid}", json={})
    assert r.status_code == 400
