"""Rounds 981-990: Script recent runs, coverage requirements count,
subscribed signals count, ODX all count, FIBEX PDUs count,
SOME/IP events count, DBC all count, jobs summary count,
NM nodes active count, recording sessions total size."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 981: Script recent runs list condensed summary ─────────────────────

def test_can_scripts_recent_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/recent/list/summary")
    assert r.status_code == 200


def test_can_scripts_recent_list_shape(client):
    r = client.get("/api/v1/can/scripts/recent/list/summary")
    data = r.get_json()
    assert "total_runs" in data
    assert "recent_count" in data
    assert "recent" in data
    assert isinstance(data["total_runs"], int)
    assert isinstance(data["recent"], list)


# ── Round 982: Coverage requirements count condensed summary ─────────────────

def test_can_coverage_requirements_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/requirements/count/summary")
    assert r.status_code == 200


def test_can_coverage_requirements_count_shape(client):
    r = client.get("/api/v1/can/coverage/requirements/count/summary")
    data = r.get_json()
    assert "requirement_count" in data
    assert isinstance(data["requirement_count"], int)
    assert data["requirement_count"] >= 0


# ── Round 983: Subscribed signals count condensed summary ────────────────────

def test_can_signals_subscribed_count_returns_200(client):
    r = client.get("/api/v1/can/signals/subscribed/count/summary")
    assert r.status_code == 200


def test_can_signals_subscribed_count_shape(client):
    r = client.get("/api/v1/can/signals/subscribed/count/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)
    assert data["signal_count"] >= 0


# ── Round 984: ODX all count condensed summary ───────────────────────────────

def test_can_odx_all_count_returns_200(client):
    r = client.get("/api/v1/can/odx/all/count/summary")
    assert r.status_code == 200


def test_can_odx_all_count_shape(client):
    r = client.get("/api/v1/can/odx/all/count/summary")
    data = r.get_json()
    assert "odx_count" in data
    assert isinstance(data["odx_count"], int)
    assert data["odx_count"] >= 0


# ── Round 985: FIBEX PDUs count condensed summary ────────────────────────────

def test_can_fibex_pdus_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_985/pdus/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 986: SOME/IP service events count condensed summary ────────────────

def test_can_someip_events_count_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_986/events/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 987: DBC all count condensed summary ───────────────────────────────

def test_can_dbc_all_count_returns_200(client):
    r = client.get("/api/v1/can/dbc/all/count/summary")
    assert r.status_code == 200


def test_can_dbc_all_count_shape(client):
    r = client.get("/api/v1/can/dbc/all/count/summary")
    data = r.get_json()
    assert "dbc_count" in data
    assert isinstance(data["dbc_count"], int)
    assert data["dbc_count"] >= 0


# ── Round 988: Jobs summary count condensed summary ──────────────────────────

def test_can_jobs_summary_count_returns_200(client):
    r = client.get("/api/v1/can/jobs/summary/count/summary")
    assert r.status_code == 200


def test_can_jobs_summary_count_shape(client):
    r = client.get("/api/v1/can/jobs/summary/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_status" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["by_status"], dict)


# ── Round 989: NM session nodes active count condensed summary ───────────────

def test_can_nm_nodes_active_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_989/nodes/active/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 990: Recording sessions total size condensed summary ───────────────

def test_can_recording_sessions_size_total_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/size/total/summary")
    assert r.status_code == 200


def test_can_recording_sessions_size_total_shape(client):
    r = client.get("/api/v1/can/recording/sessions/size/total/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "total_bytes" in data
    assert isinstance(data["session_count"], int)
    assert isinstance(data["total_bytes"], int)
