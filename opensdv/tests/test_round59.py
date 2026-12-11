"""Round 59: health check endpoint — GET /api/v1/health."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 59.1 response basics ──────────────────────────────────────────────────────

def test_health_200(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200


def test_health_no_auth_required(client):
    """Health endpoint must respond 200 even with no Authorization header."""
    from flask.testing import FlaskClient
    from opensdv.web.app import create_app
    # Call without the conftest token injection
    bare_client = create_app().test_client()
    from opensdv import auth as _auth
    # Issue a call with an empty Auth header (conftest suppresses default when empty)
    r = bare_client.get("/api/v1/health", headers={"Authorization": ""})
    # Should still return 200, not 401
    assert r.status_code == 200


def test_health_is_json(client):
    r = client.get("/api/v1/health")
    assert r.get_json() is not None


# ── 59.2 required fields ──────────────────────────────────────────────────────

def test_health_status_ok(client):
    assert client.get("/api/v1/health").get_json()["status"] == "ok"


def test_health_has_uptime(client):
    body = client.get("/api/v1/health").get_json()
    assert "uptime_s" in body
    assert isinstance(body["uptime_s"], (int, float))
    assert body["uptime_s"] >= 0


def test_health_has_version(client):
    body = client.get("/api/v1/health").get_json()
    assert "version" in body
    assert isinstance(body["version"], str)
    assert body["version"]  # non-empty


def test_health_has_channels_active(client):
    body = client.get("/api/v1/health").get_json()
    assert "channels_active" in body
    assert isinstance(body["channels_active"], int)


def test_health_has_signals_tracked(client):
    body = client.get("/api/v1/health").get_json()
    assert "signals_tracked" in body
    assert isinstance(body["signals_tracked"], int)


def test_health_has_nodes_total(client):
    body = client.get("/api/v1/health").get_json()
    assert "nodes_total" in body
    assert isinstance(body["nodes_total"], int)


def test_health_has_active_alerts(client):
    body = client.get("/api/v1/health").get_json()
    assert "active_alerts" in body
    assert isinstance(body["active_alerts"], int)


def test_health_has_recording_active(client):
    body = client.get("/api/v1/health").get_json()
    assert "recording_active" in body
    assert isinstance(body["recording_active"], bool)


# ── 59.3 values reflect runtime state ────────────────────────────────────────

def test_health_signals_tracked_count(client):
    import opensdv.runtime as rt
    import time
    with rt.signals._lock:
        rt.signals.latest["HEALTH_TEST"] = {
            "value": 1.0, "unit": "", "message": "T", "time": time.time()}
    body = client.get("/api/v1/health").get_json()
    assert body["signals_tracked"] >= 1


def test_health_recording_active_true(client):
    import opensdv.runtime as rt
    rt.recording.start()
    body = client.get("/api/v1/health").get_json()
    rt.recording.stop()
    assert body["recording_active"] is True


def test_health_recording_active_false(client):
    import opensdv.runtime as rt
    rt.recording.stop()
    body = client.get("/api/v1/health").get_json()
    assert body["recording_active"] is False
