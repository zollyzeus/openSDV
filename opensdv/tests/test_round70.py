"""Round 70: alert suppression windows — POST/GET/DELETE /can/alerts/suppress."""
import time
import pytest
from opensdv.core.alerts import AlertStore


# ── 70.1 AlertStore suppression unit tests ───────────────────────────────────

def test_suppress_returns_dict():
    store = AlertStore()
    result = store.suppress("RPM", 30.0)
    assert result["signal"] == "RPM"
    assert result["duration_s"] == 30.0
    assert result["expires_at"] > time.time()


def test_suppress_prevents_check_firing():
    store = AlertStore()
    rule = store.add({"signal": "RPM", "max": 100.0})
    store.suppress("RPM", 30.0)
    store.check("RPM", 9999.0, time.time())
    assert not any(a["rule_id"] == rule["id"] for a in store.get_active())


def test_suppress_zero_duration_raises():
    store = AlertStore()
    with pytest.raises(ValueError):
        store.suppress("RPM", 0)


def test_suppress_negative_duration_raises():
    store = AlertStore()
    with pytest.raises(ValueError):
        store.suppress("RPM", -5.0)


def test_suppress_empty_signal_raises():
    store = AlertStore()
    with pytest.raises(ValueError):
        store.suppress("", 10.0)


def test_get_suppressed_returns_active():
    store = AlertStore()
    store.suppress("RPM", 30.0)
    sups = store.get_suppressed()
    assert any(s["signal"] == "RPM" for s in sups)


def test_get_suppressed_includes_remaining_s():
    store = AlertStore()
    store.suppress("SPEED", 30.0)
    sups = store.get_suppressed()
    entry = next(s for s in sups if s["signal"] == "SPEED")
    assert entry["remaining_s"] > 0
    assert entry["remaining_s"] <= 30.0


def test_clear_suppression_returns_true():
    store = AlertStore()
    store.suppress("RPM", 30.0)
    assert store.clear_suppression("RPM") is True


def test_clear_suppression_unknown_returns_false():
    store = AlertStore()
    assert store.clear_suppression("UNKNOWN") is False


def test_after_clear_check_fires_again():
    store = AlertStore()
    rule = store.add({"signal": "RPM", "max": 100.0})
    store.suppress("RPM", 30.0)
    store.clear_suppression("RPM")
    store.check("RPM", 9999.0, time.time())
    assert any(a["rule_id"] == rule["id"] for a in store.get_active())


def test_expired_suppression_evicted_from_list():
    store = AlertStore()
    # Suppress with tiny duration then wait for expiry by manipulating internal state
    store.suppress("RPM", 60.0)
    # Manually set expiry to the past
    with store._lock:
        store._suppressed["RPM"] = time.time() - 1
    assert store.get_suppressed() == []


# ── 70.2 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _cleanup(client, signal):
    client.delete(f"/api/v1/can/alerts/suppress/{signal}")


def test_post_suppress_201(client):
    r = client.post("/api/v1/can/alerts/suppress",
                    json={"signal": "SUP_A", "duration_s": 30.0})
    _cleanup(client, "SUP_A")
    assert r.status_code == 201


def test_post_suppress_response_body(client):
    r = client.post("/api/v1/can/alerts/suppress",
                    json={"signal": "SUP_B", "duration_s": 30.0})
    _cleanup(client, "SUP_B")
    data = r.get_json()
    assert data["signal"] == "SUP_B"
    assert data["duration_s"] == 30.0


def test_post_suppress_missing_signal_400(client):
    r = client.post("/api/v1/can/alerts/suppress", json={"duration_s": 30.0})
    assert r.status_code == 400


def test_post_suppress_zero_duration_400(client):
    r = client.post("/api/v1/can/alerts/suppress",
                    json={"signal": "SUP_C", "duration_s": 0})
    assert r.status_code == 400


def test_get_suppressed_200(client):
    r = client.get("/api/v1/can/alerts/suppressed")
    assert r.status_code == 200
    assert "suppressed" in r.get_json()


def test_get_suppressed_shows_active(client):
    import opensdv.runtime as rt
    rt.alerts.suppress("SUP_D", 60.0)
    r = client.get("/api/v1/can/alerts/suppressed")
    signals = [s["signal"] for s in r.get_json()["suppressed"]]
    assert "SUP_D" in signals
    _cleanup(client, "SUP_D")


def test_delete_suppress_204(client):
    client.post("/api/v1/can/alerts/suppress",
                json={"signal": "SUP_E", "duration_s": 30.0})
    r = client.delete("/api/v1/can/alerts/suppress/SUP_E")
    assert r.status_code == 204


def test_delete_suppress_not_found_404(client):
    r = client.delete("/api/v1/can/alerts/suppress/NO_SUCH_SIGNAL")
    assert r.status_code == 404


def test_suppressed_signal_not_in_list_after_delete(client):
    import opensdv.runtime as rt
    rt.alerts.suppress("SUP_F", 60.0)
    client.delete("/api/v1/can/alerts/suppress/SUP_F")
    r = client.get("/api/v1/can/alerts/suppressed")
    signals = [s["signal"] for s in r.get_json()["suppressed"]]
    assert "SUP_F" not in signals
