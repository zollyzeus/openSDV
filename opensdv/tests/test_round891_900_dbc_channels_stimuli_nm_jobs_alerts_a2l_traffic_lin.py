"""Rounds 891-900: DBC list, channels list, stimuli count, NM sessions list,
failed jobs list, suppressed alerts list, A2L characteristics count,
traffic profile messages list, DBC messages count, LIN signals list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 891: DBC databases list condensed summary ──────────────────────────

def test_can_dbc_list_returns_200(client):
    r = client.get("/api/v1/can/dbc/list/summary")
    assert r.status_code == 200


def test_can_dbc_list_shape(client):
    r = client.get("/api/v1/can/dbc/list/summary")
    data = r.get_json()
    assert "dbc_count" in data
    assert "dbcs" in data
    assert isinstance(data["dbc_count"], int)
    assert isinstance(data["dbcs"], list)


# ── Round 892: Channels list condensed summary ────────────────────────────────

def test_can_channels_list_returns_200(client):
    r = client.get("/api/v1/can/channels/list/summary")
    assert r.status_code == 200


def test_can_channels_list_shape(client):
    r = client.get("/api/v1/can/channels/list/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "channels" in data
    assert isinstance(data["channel_count"], int)
    assert isinstance(data["channels"], list)


# ── Round 893: Stimuli count condensed summary ───────────────────────────────

def test_stimuli_count_returns_200(client):
    r = client.get("/api/v1/can/stimuli/count/summary")
    assert r.status_code == 200


def test_stimuli_count_shape(client):
    r = client.get("/api/v1/can/stimuli/count/summary")
    data = r.get_json()
    assert "stimulus_count" in data
    assert isinstance(data["stimulus_count"], int)
    assert data["stimulus_count"] >= 0


# ── Round 894: NM sessions list condensed summary ────────────────────────────

def test_nm_sessions_list_returns_200(client):
    r = client.get("/api/v1/can/nm/sessions/list/summary")
    assert r.status_code == 200


def test_nm_sessions_list_shape(client):
    r = client.get("/api/v1/can/nm/sessions/list/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "session_ids" in data
    assert isinstance(data["session_count"], int)
    assert isinstance(data["session_ids"], list)


# ── Round 895: Failed jobs list condensed summary ────────────────────────────

def test_jobs_failed_list_returns_200(client):
    r = client.get("/api/v1/can/jobs/failed/list/summary")
    assert r.status_code == 200


def test_jobs_failed_list_shape(client):
    r = client.get("/api/v1/can/jobs/failed/list/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "job_ids" in data
    assert isinstance(data["failed_count"], int)
    assert isinstance(data["job_ids"], list)


# ── Round 896: Suppressed alerts list condensed summary ──────────────────────

def test_alerts_suppressed_list_returns_200(client):
    r = client.get("/api/v1/can/alerts/suppressed/list/summary")
    assert r.status_code == 200


def test_alerts_suppressed_list_shape(client):
    r = client.get("/api/v1/can/alerts/suppressed/list/summary")
    data = r.get_json()
    assert "suppressed_count" in data
    assert "suppressed" in data
    assert isinstance(data["suppressed_count"], int)
    assert isinstance(data["suppressed"], list)


# ── Round 897: A2L characteristics count condensed summary ───────────────────

def test_can_a2l_characteristics_count_unknown(client):
    r = client.get("/api/v1/can/a2l/no_such_897/characteristics/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 898: Traffic profile messages list condensed summary ────────────────

def test_traffic_profile_messages_list_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such_898/messages/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 899: DBC messages count condensed summary ──────────────────────────

def test_can_dbc_messages_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_899/messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 900: LIN signals list condensed summary ────────────────────────────

def test_lin_signals_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_900/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
