"""Rounds 441-450: bookmarks, AI test summary, eventscripts, FIBEX signals,
LIN schedules, XCP session stats, signals window, recording sessions, stale signals, active alerts."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def xcp_session_id(client):
    r = client.post("/api/v1/xcp/sessions",
                    json={"host": "127.0.0.1", "port": 5555})
    if r.status_code not in (200, 201):
        pytest.skip(f"XCP session creation failed: {r.get_data(as_text=True)}")
    data = r.get_json()
    return data.get("session_id") or data.get("id")


# ── Round 441: UI bookmarks summary ──────────────────────────────────────────

def test_bookmarks_summary_returns_200(client):
    r = client.get("/api/v1/ui/bookmarks/summary")
    assert r.status_code == 200


def test_bookmarks_summary_shape(client):
    r = client.get("/api/v1/ui/bookmarks/summary")
    data = r.get_json()
    assert "bookmark_count" in data
    assert isinstance(data["bookmark_count"], int)


# ── Round 442: AI generate-test summary ──────────────────────────────────────

def test_ai_generate_test_summary_returns_200(client):
    r = client.get("/api/v1/ai/generate-test/summary")
    assert r.status_code == 200


def test_ai_generate_test_summary_shape(client):
    r = client.get("/api/v1/ai/generate-test/summary")
    data = r.get_json()
    assert "generated_count" in data
    assert isinstance(data["generated_count"], int)


# ── Round 443: Event scripts summary ─────────────────────────────────────────

def test_eventscripts_summary_returns_200(client):
    r = client.get("/api/v1/eventscripts/summary")
    assert r.status_code == 200


def test_eventscripts_summary_shape(client):
    r = client.get("/api/v1/eventscripts/summary")
    data = r.get_json()
    assert "run_count" in data
    assert "by_state" in data


def test_eventscripts_summary_types(client):
    r = client.get("/api/v1/eventscripts/summary")
    data = r.get_json()
    assert isinstance(data["run_count"], int)
    assert isinstance(data["by_state"], dict)


# ── Round 444: FIBEX signals summary ─────────────────────────────────────────

def test_fibex_signals_summary_unknown(client):
    r = client.get("/api/v1/fibex/no_such_444/signals/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_signals_summary_shape(client):
    r = client.get("/api/v1/fibex")
    if r.status_code != 200:
        pytest.skip("FIBEX listing unavailable")
    fibexes = r.get_json().get("fibex_files", r.get_json().get("fibexes", []))
    if not fibexes:
        pytest.skip("no FIBEX files loaded")
    fid = fibexes[0]["id"]
    r2 = client.get(f"/api/v1/fibex/{fid}/signals/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "signal_count" in data
    assert "frame_count" in data


# ── Round 445: LIN schedules summary ─────────────────────────────────────────

def test_lin_schedules_summary_returns_200(client):
    r = client.get("/api/v1/lin/schedules/summary")
    assert r.status_code == 200


def test_lin_schedules_summary_shape(client):
    r = client.get("/api/v1/lin/schedules/summary")
    data = r.get_json()
    assert "active" in data
    assert "slot_count" in data
    assert "ldf_count" in data


# ── Round 446: XCP session stats ─────────────────────────────────────────────

def test_xcp_session_stats_unknown(client):
    r = client.get("/api/v1/xcp/sessions/no_such_446/stats")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_xcp_session_stats_shape(client, xcp_session_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_session_id}/stats")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "host" in data
    assert "connected" in data


# ── Round 447: Active signals window summary ──────────────────────────────────

def test_signals_window_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/window/summary")
    assert r.status_code == 200


def test_signals_window_summary_shape(client):
    r = client.get("/api/v1/can/signals/window/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert "signal_names" in data


def test_signals_window_summary_types(client):
    r = client.get("/api/v1/can/signals/window/summary")
    data = r.get_json()
    assert isinstance(data["signal_count"], int)
    assert isinstance(data["signal_names"], list)


# ── Round 448: Recording sessions aggregate summary ───────────────────────────

def test_recording_sessions_aggregate_summary_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/summary")
    assert r.status_code == 200


def test_recording_sessions_aggregate_summary_shape(client):
    r = client.get("/api/v1/can/recording/sessions/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "active" in data
    assert "stopped" in data


def test_recording_sessions_aggregate_summary_types(client):
    r = client.get("/api/v1/can/recording/sessions/summary")
    data = r.get_json()
    assert isinstance(data["session_count"], int)
    assert data["active"] + data["stopped"] == data["session_count"]


# ── Round 449: Stale signals summary ─────────────────────────────────────────

def test_signals_stale_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/stale/summary")
    assert r.status_code == 200


def test_signals_stale_summary_shape(client):
    r = client.get("/api/v1/can/signals/stale/summary")
    data = r.get_json()
    assert "total_signals" in data
    assert "stale" in data
    assert "live" in data


def test_signals_stale_summary_math(client):
    r = client.get("/api/v1/can/signals/stale/summary")
    data = r.get_json()
    assert data["stale"] + data["live"] == data["total_signals"]


# ── Round 450: Active alerts summary ─────────────────────────────────────────

def test_alerts_active_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/active/summary")
    assert r.status_code == 200


def test_alerts_active_summary_shape(client):
    r = client.get("/api/v1/can/alerts/active/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "by_severity" in data


def test_alerts_active_summary_types(client):
    r = client.get("/api/v1/can/alerts/active/summary")
    data = r.get_json()
    assert isinstance(data["active_count"], int)
    assert isinstance(data["by_severity"], dict)
