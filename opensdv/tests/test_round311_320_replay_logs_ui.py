"""Rounds 311-320: Replay list, audit event, logs, UI notification/bookmark extensions."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def notification_id(client):
    """Create a notification and return its id."""
    r = client.post("/api/v1/ui/notifications",
                    json={"title": "Test", "message": "hello", "level": "info"})
    assert r.status_code == 201
    return r.get_json()["id"]


@pytest.fixture
def bookmark_id(client):
    """Create a bookmark and return its id."""
    r = client.post("/api/v1/ui/bookmarks",
                    json={"name": "test_bm", "url": "/api/v1/health"})
    assert r.status_code == 201
    return r.get_json()["id"]


@pytest.fixture
def audit_event_id(client):
    """Record an audit entry and return its id."""
    from opensdv.runtime import audit as _audit
    entry = _audit.record("test.event.311", actor="admin", details={"x": 1})
    return entry["id"]


# ── Round 311: List all replays ───────────────────────────────────────────────

def test_list_replays_returns_200(client):
    r = client.get("/api/v1/replay")
    assert r.status_code == 200


def test_list_replays_shape(client):
    r = client.get("/api/v1/replay")
    data = r.get_json()
    assert "replays" in data
    assert "count" in data


def test_list_replays_count(client):
    r = client.get("/api/v1/replay")
    assert isinstance(r.get_json()["count"], int)


# ── Round 312: Replay summary ─────────────────────────────────────────────────

def test_replay_summary_returns_200(client):
    r = client.get("/api/v1/replay/summary")
    assert r.status_code == 200


def test_replay_summary_shape(client):
    r = client.get("/api/v1/replay/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_state" in data


# ── Round 313: Script run get ─────────────────────────────────────────────────

def test_run_get_unknown(client):
    r = client.get("/api/v1/runs/no_such_run")
    assert r.status_code == 404


def test_run_get_error_key(client):
    r = client.get("/api/v1/runs/no_such_run")
    assert "error" in r.get_json()


# ── Round 314: Audit event get ────────────────────────────────────────────────

def test_audit_event_get_unknown(client):
    r = client.get("/api/v1/audit/no_such")
    assert r.status_code == 404


def test_audit_event_get_returns_200(client, audit_event_id):
    r = client.get(f"/api/v1/audit/{audit_event_id}")
    assert r.status_code == 200


def test_audit_event_get_shape(client, audit_event_id):
    r = client.get(f"/api/v1/audit/{audit_event_id}")
    data = r.get_json()
    assert "id" in data
    assert "action" in data
    assert "actor" in data


# ── Round 315: Notification get ───────────────────────────────────────────────

def test_notification_get_unknown(client):
    r = client.get("/api/v1/ui/notifications/no_such")
    assert r.status_code == 404


def test_notification_get_returns_200(client, notification_id):
    r = client.get(f"/api/v1/ui/notifications/{notification_id}")
    assert r.status_code == 200


def test_notification_get_shape(client, notification_id):
    r = client.get(f"/api/v1/ui/notifications/{notification_id}")
    data = r.get_json()
    assert "id" in data
    assert "title" in data
    assert "message" in data


# ── Round 316: Bookmark get ───────────────────────────────────────────────────

def test_bookmark_get_unknown(client):
    r = client.get("/api/v1/ui/bookmarks/no_such")
    assert r.status_code == 404


def test_bookmark_get_returns_200(client, bookmark_id):
    r = client.get(f"/api/v1/ui/bookmarks/{bookmark_id}")
    assert r.status_code == 200


def test_bookmark_get_shape(client, bookmark_id):
    r = client.get(f"/api/v1/ui/bookmarks/{bookmark_id}")
    data = r.get_json()
    assert "id" in data
    assert "name" in data


# ── Round 317: Log summary ────────────────────────────────────────────────────

def test_logs_summary_returns_200(client):
    r = client.get("/api/v1/logs/summary")
    assert r.status_code == 200


def test_logs_summary_shape(client):
    r = client.get("/api/v1/logs/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_level" in data
    assert "by_source" in data


# ── Round 318: Log search ─────────────────────────────────────────────────────

def test_logs_search_missing_q(client):
    r = client.get("/api/v1/logs/search")
    assert r.status_code == 400


def test_logs_search_returns_200(client):
    r = client.get("/api/v1/logs/search?q=system")
    assert r.status_code == 200


def test_logs_search_shape(client):
    r = client.get("/api/v1/logs/search?q=system")
    data = r.get_json()
    assert "matches" in data
    assert "count" in data
    assert "query" in data


# ── Round 319: AI generated scripts history ───────────────────────────────────

def test_ai_history_returns_200(client):
    r = client.get("/api/v1/ai/generate-test/history")
    assert r.status_code == 200


def test_ai_history_shape(client):
    r = client.get("/api/v1/ai/generate-test/history")
    data = r.get_json()
    assert "scripts" in data
    assert "count" in data


def test_ai_history_count(client):
    r = client.get("/api/v1/ai/generate-test/history")
    assert isinstance(r.get_json()["count"], int)


# ── Round 320: Notification summary ──────────────────────────────────────────

def test_notifications_summary_returns_200(client):
    r = client.get("/api/v1/ui/notifications/summary")
    assert r.status_code == 200


def test_notifications_summary_shape(client):
    r = client.get("/api/v1/ui/notifications/summary")
    data = r.get_json()
    assert "count" in data
    assert "unread" in data
    assert "read" in data
    assert "by_level" in data


def test_notifications_summary_after_create(client, notification_id):
    r = client.get("/api/v1/ui/notifications/summary")
    assert r.get_json()["count"] >= 1
    assert r.get_json()["unread"] >= 1
