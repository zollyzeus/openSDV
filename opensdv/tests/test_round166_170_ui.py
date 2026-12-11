"""Rounds 166-170: UI — user preferences, dashboard layout, bookmarks, notifications, config."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 166: user preferences ──────────────────────────────────────────────

def test_get_preferences_returns_200(client):
    r = client.get("/api/v1/users/me/preferences")
    assert r.status_code == 200


def test_get_preferences_shape(client):
    r = client.get("/api/v1/users/me/preferences")
    data = r.get_json()
    assert "preferences" in data and "user" in data


def test_put_preferences_stores(client):
    r = client.put("/api/v1/users/me/preferences",
                   json={"theme": "dark", "language": "en"})
    assert r.status_code == 200
    assert r.get_json()["preferences"]["theme"] == "dark"


def test_patch_preferences_merges(client):
    client.put("/api/v1/users/me/preferences", json={"theme": "light"})
    client.patch("/api/v1/users/me/preferences", json={"font_size": 14})
    r = client.get("/api/v1/users/me/preferences")
    prefs = r.get_json()["preferences"]
    assert prefs.get("theme") == "light"
    assert prefs.get("font_size") == 14


def test_put_preferences_invalid_body(client):
    r = client.put("/api/v1/users/me/preferences", json=["list-not-dict"])
    assert r.status_code == 400


# ── Round 167: dashboard layout ───────────────────────────────────────────────

def test_get_layout_default(client):
    r = client.get("/api/v1/ui/dashboard/layout")
    assert r.status_code == 200
    data = r.get_json()
    assert "layout" in data


def test_put_layout_stores(client):
    layout = {"widgets": [{"type": "signals", "col": 0, "row": 0}]}
    r = client.put("/api/v1/ui/dashboard/layout", json=layout)
    assert r.status_code == 200
    assert r.get_json()["layout"]["widgets"][0]["type"] == "signals"


def test_put_layout_persists(client):
    layout = {"widgets": [{"type": "alerts", "col": 1, "row": 0}]}
    client.put("/api/v1/ui/dashboard/layout", json=layout)
    r = client.get("/api/v1/ui/dashboard/layout")
    assert r.get_json()["layout"]["widgets"][0]["type"] == "alerts"


# ── Round 168: UI bookmarks ───────────────────────────────────────────────────

def test_create_bookmark_returns_201(client):
    r = client.post("/api/v1/ui/bookmarks",
                    json={"name": "My Signals", "url": "/signals"})
    assert r.status_code == 201


def test_create_bookmark_shape(client):
    r = client.post("/api/v1/ui/bookmarks",
                    json={"name": "Channel View", "url": "/channels/vcan0"})
    data = r.get_json()
    assert "id" in data and "name" in data


def test_list_bookmarks_returns_200(client):
    r = client.get("/api/v1/ui/bookmarks")
    assert r.status_code == 200
    assert "bookmarks" in r.get_json()


def test_create_bookmark_no_name(client):
    r = client.post("/api/v1/ui/bookmarks", json={"url": "/signals"})
    assert r.status_code == 400


def test_delete_bookmark(client):
    r = client.post("/api/v1/ui/bookmarks",
                    json={"name": "ToDelete", "url": "/x"})
    bm_id = r.get_json()["id"]
    r2 = client.delete(f"/api/v1/ui/bookmarks/{bm_id}")
    assert r2.status_code == 204


def test_delete_bookmark_unknown(client):
    r = client.delete("/api/v1/ui/bookmarks/nonexistent")
    assert r.status_code == 404


# ── Round 169: UI notifications ───────────────────────────────────────────────

def test_list_notifications_returns_200(client):
    r = client.get("/api/v1/ui/notifications")
    assert r.status_code == 200


def test_create_notification(client):
    r = client.post("/api/v1/ui/notifications",
                    json={"title": "Info", "message": "Deployment complete",
                          "level": "info"})
    assert r.status_code == 201


def test_mark_notification_read(client):
    r = client.post("/api/v1/ui/notifications",
                    json={"title": "Test", "message": "Read me"})
    n_id = r.get_json()["id"]
    r2 = client.patch(f"/api/v1/ui/notifications/{n_id}/read")
    assert r2.status_code == 200
    assert r2.get_json()["read"] is True


def test_delete_notification(client):
    r = client.post("/api/v1/ui/notifications",
                    json={"title": "Transient"})
    n_id = r.get_json()["id"]
    r2 = client.delete(f"/api/v1/ui/notifications/{n_id}")
    assert r2.status_code == 204


def test_delete_notification_unknown(client):
    r = client.delete("/api/v1/ui/notifications/nonexistent")
    assert r.status_code == 404


# ── Round 170: UI config ──────────────────────────────────────────────────────

def test_ui_config_returns_200(client):
    r = client.get("/api/v1/ui/config")
    assert r.status_code == 200


def test_ui_config_shape(client):
    r = client.get("/api/v1/ui/config")
    data = r.get_json()
    assert "version" in data
    assert "features" in data
    assert "channels" in data


def test_ui_config_features(client):
    r = client.get("/api/v1/ui/config")
    features = r.get_json()["features"]
    assert "recording" in features
    assert "websocket_push" in features


def test_ui_config_ui_section(client):
    r = client.get("/api/v1/ui/config")
    ui_cfg = r.get_json()["ui"]
    assert "theme" in ui_cfg
    assert "max_history_rows" in ui_cfg
