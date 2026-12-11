"""Round 140: Auth WebSocket events — login_success, login_failed, logout, user_created."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_login_success_emits_auth_event(client):
    from opensdv.core.events import reset_backlog, backlog
    from opensdv import auth as _auth
    # Ensure a dedicated test user with a known password
    _auth.store().ensure("login-event-test-140", "loginpass1234", "viewer")
    reset_backlog()
    r = client.post("/api/v1/auth/login",
                    json={"username": "login-event-test-140", "password": "loginpass1234"},
                    headers={"Authorization": ""})
    assert r.status_code == 200
    entries = backlog(event="auth_event")
    success = [e for e in entries if e["data"].get("type") == "login_success"]
    assert success, "No login_success auth_event emitted"
    assert success[-1]["data"].get("actor") == "login-event-test-140"


def test_login_failed_emits_auth_event(client):
    from opensdv.core.events import reset_backlog, backlog
    reset_backlog()
    client.post("/api/v1/auth/login",
                json={"username": "nobody", "password": "wrongpass"})
    entries = backlog(event="auth_event")
    failures = [e for e in entries if e["data"].get("type") == "login_failed"]
    assert failures, "No login_failed auth_event emitted"


def test_logout_emits_auth_event(client):
    from opensdv.core.events import reset_backlog, backlog
    reset_backlog()
    r = client.post("/api/v1/auth/logout")
    assert r.status_code == 200
    entries = backlog(event="auth_event")
    logouts = [e for e in entries if e["data"].get("type") == "logout"]
    assert logouts, "No logout auth_event emitted"
    assert logouts[-1]["data"].get("actor") == "pytest-admin"


def test_user_created_emits_auth_event(client):
    from opensdv.core.events import reset_backlog, backlog
    reset_backlog()
    client.post("/api/v1/auth/users", json={
        "username": "auth-event-test-user", "password": "password1234", "role": "viewer"
    })
    entries = backlog(event="auth_event")
    created = [e for e in entries if e["data"].get("type") == "user_created"]
    assert created, "No user_created auth_event emitted"


def test_auth_event_is_listed_in_ws_events(client):
    r = client.get("/api/v1/ws/events")
    assert r.status_code == 200
    names = [e["name"] for e in r.get_json()["events"]]
    assert "auth_event" in names


def test_auth_event_payload_has_ts_field(client):
    from opensdv.core.events import reset_backlog, backlog
    reset_backlog()
    client.post("/api/v1/auth/login",
                json={"username": "pytest-admin", "password": "pytest-only-password"})
    entries = backlog(event="auth_event")
    assert entries, "No auth_events in backlog"
    assert "ts" in entries[-1]
    assert isinstance(entries[-1]["ts"], float)
