"""Rounds 221-230: XCP session extensions and log management."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def xcp_id(client):
    """An XCP session pre-injected into the registry (no real slave needed)."""
    from opensdv.web._xcp_sessions import xcp_sessions, _XcpSession
    sess = _XcpSession("127.0.0.1", 17725)
    xcp_sessions[sess.session_id] = sess
    yield sess.session_id
    xcp_sessions.pop(sess.session_id, None)


# ── Round 221: get single XCP session ────────────────────────────────────────

def test_xcp_get_unknown(client):
    r = client.get("/api/v1/xcp/sessions/xcp_nope")
    assert r.status_code == 404


def test_xcp_get_returns_200(client, xcp_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_id}")
    assert r.status_code == 200


def test_xcp_get_shape(client, xcp_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_id}")
    data = r.get_json()
    assert "session_id" in data
    assert "host" in data
    assert "connected" in data


# ── Round 222: XCP summary ────────────────────────────────────────────────────

def test_xcp_summary_returns_200(client):
    r = client.get("/api/v1/xcp/sessions/summary")
    assert r.status_code == 200


def test_xcp_summary_shape(client):
    r = client.get("/api/v1/xcp/sessions/summary")
    data = r.get_json()
    assert "count" in data
    assert "connected" in data
    assert "disconnected" in data
    assert "sessions" in data


def test_xcp_summary_count(client, xcp_id):
    r = client.get("/api/v1/xcp/sessions/summary")
    assert r.get_json()["count"] >= 1


# ── Round 223: XCP session disconnect ─────────────────────────────────────────

def test_xcp_disconnect_unknown(client):
    r = client.post("/api/v1/xcp/sessions/xcp_nope/disconnect")
    assert r.status_code == 404


def test_xcp_disconnect_returns_200(client, xcp_id):
    r = client.post(f"/api/v1/xcp/sessions/{xcp_id}/disconnect")
    assert r.status_code == 200


def test_xcp_disconnect_marks_disconnected(client, xcp_id):
    client.post(f"/api/v1/xcp/sessions/{xcp_id}/disconnect")
    r = client.get(f"/api/v1/xcp/sessions/{xcp_id}")
    assert r.get_json()["connected"] is False


# ── Round 224: XCP session reconnect ─────────────────────────────────────────

def test_xcp_reconnect_unknown(client):
    r = client.post("/api/v1/xcp/sessions/xcp_nope/reconnect")
    assert r.status_code == 404


def test_xcp_reconnect_no_slave(client, xcp_id):
    # no slave listening so connect will fail → 502
    r = client.post(f"/api/v1/xcp/sessions/{xcp_id}/reconnect")
    assert r.status_code in (200, 502)


# ── Round 225: XCP session status ────────────────────────────────────────────

def test_xcp_status_unknown(client):
    r = client.get("/api/v1/xcp/sessions/xcp_nope/status")
    assert r.status_code == 404


def test_xcp_status_returns_200(client, xcp_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_id}/status")
    assert r.status_code == 200


def test_xcp_status_has_master_ready(client, xcp_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_id}/status")
    assert "master_ready" in r.get_json()


# ── Round 226: log stats ──────────────────────────────────────────────────────

def test_log_stats_returns_200(client):
    r = client.get("/api/v1/can/log/stats")
    assert r.status_code == 200


def test_log_stats_shape(client):
    r = client.get("/api/v1/can/log/stats")
    data = r.get_json()
    assert "total" in data
    assert "by_level" in data
    assert "by_source" in data


def test_log_stats_counts_after_add(client):
    client.post("/api/v1/can/log", json={"message": "test stat entry", "level": "WARNING"})
    r = client.get("/api/v1/can/log/stats")
    assert r.get_json()["total"] >= 1


# ── Round 227-228: log filter ─────────────────────────────────────────────────

def test_get_log_filter_returns_200(client):
    r = client.get("/api/v1/can/log/filter")
    assert r.status_code == 200


def test_get_log_filter_shape(client):
    r = client.get("/api/v1/can/log/filter")
    assert "filter" in r.get_json()


def test_set_log_filter_returns_200(client):
    r = client.post("/api/v1/can/log/filter",
                    json={"level": "WARNING", "source": "can"})
    assert r.status_code == 200


def test_set_log_filter_invalid_level(client):
    r = client.post("/api/v1/can/log/filter", json={"level": "VERBOSE"})
    assert r.status_code == 400


def test_set_log_filter_null_clears(client):
    client.post("/api/v1/can/log/filter", json={"level": "ERROR", "source": None})
    client.post("/api/v1/can/log/filter", json={"level": None})
    r = client.get("/api/v1/can/log/filter")
    assert r.get_json()["filter"]["level"] is None


# ── Round 229: log sources ────────────────────────────────────────────────────

def test_log_sources_returns_200(client):
    r = client.get("/api/v1/can/log/sources")
    assert r.status_code == 200


def test_log_sources_shape(client):
    r = client.get("/api/v1/can/log/sources")
    data = r.get_json()
    assert "sources" in data
    assert "count" in data


def test_log_sources_after_entry(client):
    client.post("/api/v1/can/log", json={"message": "src test", "source": "mytestsource"})
    r = client.get("/api/v1/can/log/sources")
    assert "mytestsource" in r.get_json()["sources"]


# ── Round 230: log export text ────────────────────────────────────────────────

def test_log_export_txt_returns_200(client):
    r = client.get("/api/v1/can/log/export.txt")
    assert r.status_code == 200


def test_log_export_txt_content_type(client):
    r = client.get("/api/v1/can/log/export.txt")
    assert "text/plain" in r.content_type


def test_log_export_txt_invalid_limit(client):
    r = client.get("/api/v1/can/log/export.txt?limit=abc")
    assert r.status_code == 400


def test_log_export_txt_has_content(client):
    client.post("/api/v1/can/log", json={"message": "export_test_msg"})
    r = client.get("/api/v1/can/log/export.txt")
    assert b"export_test_msg" in r.data
