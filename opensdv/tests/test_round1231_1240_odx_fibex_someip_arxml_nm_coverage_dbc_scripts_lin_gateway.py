"""Rounds 1231-1240: ODX comparams list, FIBEX ECU names, SOME/IP ports list,
ARXML frame receivers, NM session IDs, coverage summary name,
DBC total DLC, scripts by status, LDF publishers, gateway active list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1231: ODX comparams list condensed summary ─────────────────────────

def test_can_odx_comparams_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1231/comparams/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1232: FIBEX ECU names list condensed summary ───────────────────────

def test_can_fibex_ecus_names_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1232/ecus/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1233: SOME/IP ports list condensed summary ─────────────────────────

def test_can_someip_ports_list_returns_200(client):
    r = client.get("/api/v1/can/someip/ports/list/summary")
    assert r.status_code == 200


def test_can_someip_ports_list_shape(client):
    r = client.get("/api/v1/can/someip/ports/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "ports" in data
    assert isinstance(data["ports"], list)


# ── Round 1234: ARXML frame receivers list condensed summary ─────────────────

def test_can_arxml_frame_receivers_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1234/frame/MyFrame/receivers/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1235: NM sessions all IDs condensed summary ────────────────────────

def test_can_nm_sessions_all_ids_returns_200(client):
    r = client.get("/api/v1/can/nm/sessions/all/ids/summary")
    assert r.status_code == 200


def test_can_nm_sessions_all_ids_shape(client):
    r = client.get("/api/v1/can/nm/sessions/all/ids/summary")
    data = r.get_json()
    assert "count" in data
    assert "session_ids" in data
    assert isinstance(data["session_ids"], list)


# ── Round 1236: Coverage summary name condensed summary ──────────────────────

def test_can_coverage_summary_name_returns_200(client):
    r = client.get("/api/v1/can/coverage/summary/name/summary")
    assert r.status_code == 200


def test_can_coverage_summary_name_shape(client):
    r = client.get("/api/v1/can/coverage/summary/name/summary")
    data = r.get_json()
    assert "name" in data
    assert "run_id" in data


# ── Round 1237: DBC messages total DLC condensed summary ─────────────────────

def test_can_dbc_total_dlc_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1237/messages/total/dlc/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1238: Scripts count by status condensed summary ────────────────────

def test_can_scripts_count_by_status_returns_200(client):
    r = client.get("/api/v1/can/scripts/count/by-status/summary")
    assert r.status_code == 200


def test_can_scripts_count_by_status_shape(client):
    r = client.get("/api/v1/can/scripts/count/by-status/summary")
    data = r.get_json()
    assert "by_status" in data
    assert "total_scripts" in data
    assert isinstance(data["by_status"], dict)


# ── Round 1239: LDF publishers list condensed summary ────────────────────────

def test_can_lin_publishers_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1239/publishers/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1240: Gateway active rules list condensed summary ──────────────────

def test_can_gateway_active_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/active/list/summary")
    assert r.status_code == 200


def test_can_gateway_active_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/active/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "rule_ids" in data
    assert isinstance(data["rule_ids"], list)
