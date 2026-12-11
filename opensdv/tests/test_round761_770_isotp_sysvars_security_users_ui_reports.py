"""Rounds 761-770: ISO-TP session config, sysvars schema count, security algorithm,
user preferences count, UI config/dashboard, notification/bookmark, health/diagnostics reports."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 761: ISO-TP session config condensed summary ───────────────────────

def test_isotp_session_config_unknown(client):
    r = client.get("/api/v1/can/isotp/sessions/no_such_761/config/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 762: Sysvars schema count condensed summary ────────────────────────

def test_sysvars_schema_count_returns_200(client):
    r = client.get("/api/v1/sysvars/schema/count/summary")
    assert r.status_code == 200


def test_sysvars_schema_count_shape(client):
    r = client.get("/api/v1/sysvars/schema/count/summary")
    data = r.get_json()
    assert "schema_count" in data
    assert isinstance(data["schema_count"], int)
    assert data["schema_count"] >= 0


# ── Round 763: Security algorithm condensed summary ──────────────────────────

def test_security_algorithm_unknown(client):
    r = client.get("/api/v1/can/security/algorithms/no_such_algo_763/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 764: User preferences count condensed summary ──────────────────────

def test_user_preferences_count_returns_200(client):
    r = client.get("/api/v1/users/me/preferences/count/summary")
    assert r.status_code == 200


def test_user_preferences_count_shape(client):
    r = client.get("/api/v1/users/me/preferences/count/summary")
    data = r.get_json()
    assert "preference_count" in data
    assert isinstance(data["preference_count"], int)
    assert data["preference_count"] >= 0


# ── Round 765: UI config condensed summary ───────────────────────────────────

def test_ui_config_returns_200(client):
    r = client.get("/api/v1/ui/config/summary")
    assert r.status_code == 200


def test_ui_config_shape(client):
    r = client.get("/api/v1/ui/config/summary")
    data = r.get_json()
    assert "version" in data
    assert "channel_count" in data
    assert isinstance(data["channel_count"], int)


# ── Round 766: Dashboard layout condensed summary ────────────────────────────

def test_dashboard_layout_returns_200(client):
    r = client.get("/api/v1/ui/dashboard/layout/summary")
    assert r.status_code == 200


def test_dashboard_layout_shape(client):
    r = client.get("/api/v1/ui/dashboard/layout/summary")
    data = r.get_json()
    assert "widget_count" in data
    assert isinstance(data["widget_count"], int)
    assert data["widget_count"] >= 0


# ── Round 767: Single notification condensed summary ─────────────────────────

def test_notification_summary_unknown(client):
    r = client.get("/api/v1/ui/notifications/no_such_767/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 768: Single bookmark condensed summary ─────────────────────────────

def test_bookmark_summary_unknown(client):
    r = client.get("/api/v1/ui/bookmarks/no_such_768/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 769: Health report condensed summary ───────────────────────────────

def test_report_health_returns_200(client):
    r = client.get("/api/v1/can/report/health/summary")
    assert r.status_code == 200


def test_report_health_shape(client):
    r = client.get("/api/v1/can/report/health/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "node_count" in data
    assert "signal_count" in data
    assert "running_nodes" in data
    assert isinstance(data["channel_count"], int)
    assert isinstance(data["node_count"], int)


# ── Round 770: Diagnostics report condensed summary ──────────────────────────

def test_report_diagnostics_returns_200(client):
    r = client.get("/api/v1/can/report/diagnostics/summary")
    assert r.status_code == 200


def test_report_diagnostics_shape(client):
    r = client.get("/api/v1/can/report/diagnostics/summary")
    data = r.get_json()
    assert "active_dtc_count" in data
    assert "history_count" in data
    assert isinstance(data["active_dtc_count"], int)
    assert isinstance(data["history_count"], int)
