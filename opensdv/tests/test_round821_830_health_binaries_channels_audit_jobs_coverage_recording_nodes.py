"""Rounds 821-830: health summary, binaries/channels count, channel messages count,
audit recent count, jobs history count, coverage requirement, job output count,
recording session rate, node messages rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 821: Health condensed summary ──────────────────────────────────────

def test_health_summary_returns_200(client):
    r = client.get("/api/v1/health/summary")
    assert r.status_code == 200


def test_health_summary_shape(client):
    r = client.get("/api/v1/health/summary")
    data = r.get_json()
    assert "uptime_s" in data
    assert "channels_active" in data
    assert "signals_tracked" in data
    assert "recording_active" in data
    assert isinstance(data["uptime_s"], (int, float))


# ── Round 822: Binaries count condensed summary ───────────────────────────────

def test_binaries_count_returns_200(client):
    r = client.get("/api/v1/binaries/count/summary")
    assert r.status_code == 200


def test_binaries_count_shape(client):
    r = client.get("/api/v1/binaries/count/summary")
    data = r.get_json()
    assert "binary_count" in data
    assert isinstance(data["binary_count"], int)
    assert data["binary_count"] >= 0


# ── Round 823: All channels count condensed summary ──────────────────────────

def test_channels_count_returns_200(client):
    r = client.get("/api/v1/channels/count/summary")
    assert r.status_code == 200


def test_channels_count_shape(client):
    r = client.get("/api/v1/channels/count/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert isinstance(data["channel_count"], int)
    assert data["channel_count"] >= 0


# ── Round 824: Channel messages count condensed summary ──────────────────────

def test_channel_messages_count_unknown(client):
    r = client.get("/api/v1/channels/no_such_824/messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 825: Audit recent count condensed summary ──────────────────────────

def test_audit_recent_count_returns_200(client):
    r = client.get("/api/v1/audit/recent/count/summary")
    assert r.status_code == 200


def test_audit_recent_count_shape(client):
    r = client.get("/api/v1/audit/recent/count/summary")
    data = r.get_json()
    assert "recent_count" in data
    assert isinstance(data["recent_count"], int)
    assert data["recent_count"] >= 0


# ── Round 826: Jobs history count condensed summary ──────────────────────────

def test_jobs_history_count_returns_200(client):
    r = client.get("/api/v1/jobs/history/count/summary")
    assert r.status_code == 200


def test_jobs_history_count_shape(client):
    r = client.get("/api/v1/jobs/history/count/summary")
    data = r.get_json()
    assert "history_count" in data
    assert isinstance(data["history_count"], int)
    assert data["history_count"] >= 0


# ── Round 827: Coverage requirement condensed summary ────────────────────────

def test_coverage_requirement_no_report(client):
    r = client.get("/api/v1/coverage/requirements/REQ-001/summary")
    assert r.status_code in (200, 404)


# ── Round 828: Job output count condensed summary ────────────────────────────

def test_job_output_count_unknown(client):
    r = client.get("/api/v1/jobs/no_such_828/output/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 829: Recording session rate condensed summary ──────────────────────

def test_recording_session_rate_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_829/rate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 830: CAN node messages rate condensed summary ──────────────────────

def test_node_messages_rate_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_830/messages/rate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
