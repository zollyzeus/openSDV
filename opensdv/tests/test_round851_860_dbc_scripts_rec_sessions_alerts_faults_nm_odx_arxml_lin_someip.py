"""Rounds 851-860: DBC signals list, scripts list, recording sessions list,
alerts rules list, faults rules list, NM session nodes list, ODX services list,
ARXML clusters list, LIN schedules list, SOME/IP services list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 851: DBC signals list condensed summary ─────────────────────────────

def test_dbc_signals_list_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_851/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 852: Scripts list condensed summary ─────────────────────────────────

def test_scripts_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/list/summary")
    assert r.status_code == 200


def test_scripts_list_shape(client):
    r = client.get("/api/v1/can/scripts/list/summary")
    data = r.get_json()
    assert "script_count" in data
    assert "scripts" in data
    assert isinstance(data["script_count"], int)
    assert isinstance(data["scripts"], list)


# ── Round 853: Recording sessions list condensed summary ─────────────────────

def test_recording_sessions_list_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/list/summary")
    assert r.status_code == 200


def test_recording_sessions_list_shape(client):
    r = client.get("/api/v1/can/recording/sessions/list/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "sessions" in data
    assert isinstance(data["session_count"], int)
    assert isinstance(data["sessions"], list)


# ── Round 854: Alert rules list condensed summary ─────────────────────────────

def test_alerts_rules_list_returns_200(client):
    r = client.get("/api/v1/can/alerts/rules/list/summary")
    assert r.status_code == 200


def test_alerts_rules_list_shape(client):
    r = client.get("/api/v1/can/alerts/rules/list/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "rules" in data
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["rules"], list)


# ── Round 855: Fault injection rules list condensed summary ───────────────────

def test_faults_rules_list_returns_200(client):
    r = client.get("/api/v1/can/faults/rules/list/summary")
    assert r.status_code == 200


def test_faults_rules_list_shape(client):
    r = client.get("/api/v1/can/faults/rules/list/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "rule_ids" in data
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["rule_ids"], list)


# ── Round 856: NM session nodes list condensed summary ───────────────────────

def test_nm_session_nodes_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_856/nodes/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 857: ODX services list condensed summary ────────────────────────────

def test_odx_services_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_857/services/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 858: ARXML clusters list condensed summary ─────────────────────────

def test_arxml_clusters_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_858/clusters/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 859: LIN schedules list condensed summary ──────────────────────────

def test_lin_schedules_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_859/schedules/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 860: SOME/IP services list condensed summary ───────────────────────

def test_someip_services_list_returns_200(client):
    r = client.get("/api/v1/can/someip/services/list/summary")
    assert r.status_code == 200


def test_someip_services_list_shape(client):
    r = client.get("/api/v1/can/someip/services/list/summary")
    data = r.get_json()
    assert "service_count" in data
    assert "service_ids" in data
    assert isinstance(data["service_count"], int)
    assert isinstance(data["service_ids"], list)
