"""Rounds 961-970: ARXML frames count, ODX services count, job progress,
channel error frames, replay status, SOME/IP subscriptions count,
DBC signals count, NM sessions count, replay sessions count, unack alerts count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 961: ARXML frames count condensed summary ──────────────────────────

def test_can_arxml_frames_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_961/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 962: ODX services count condensed summary ──────────────────────────

def test_can_odx_services_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_962/services/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 963: Job progress condensed summary ────────────────────────────────

def test_can_job_progress_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_963/progress/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 964: Channel error frames count condensed summary ──────────────────

def test_channel_errors_count_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_964/errors/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 965: Replay session status condensed summary ───────────────────────

def test_replay_session_status_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_965/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 966: SOME/IP service subscriptions count condensed summary ─────────

def test_someip_subscriptions_count_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_966/subscriptions/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 967: DBC total signals count condensed summary ─────────────────────

def test_can_dbc_signals_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_967/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 968: NM sessions count condensed summary ───────────────────────────

def test_nm_sessions_count_returns_200(client):
    r = client.get("/api/v1/can/nm/sessions/count/summary")
    assert r.status_code == 200


def test_nm_sessions_count_shape(client):
    r = client.get("/api/v1/can/nm/sessions/count/summary")
    data = r.get_json()
    assert "session_count" in data
    assert isinstance(data["session_count"], int)
    assert data["session_count"] >= 0


# ── Round 969: Replay sessions count condensed summary ───────────────────────

def test_can_replays_sessions_count_returns_200(client):
    r = client.get("/api/v1/can/replays/sessions/count/summary")
    assert r.status_code == 200


def test_can_replays_sessions_count_shape(client):
    r = client.get("/api/v1/can/replays/sessions/count/summary")
    data = r.get_json()
    assert "session_count" in data
    assert isinstance(data["session_count"], int)
    assert data["session_count"] >= 0


# ── Round 970: Unacknowledged alerts count condensed summary ─────────────────

def test_alerts_unack_count_returns_200(client):
    r = client.get("/api/v1/can/alerts/unack/count/summary")
    assert r.status_code == 200


def test_alerts_unack_count_shape(client):
    r = client.get("/api/v1/can/alerts/unack/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "unack_count" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["unack_count"], int)
