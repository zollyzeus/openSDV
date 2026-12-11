"""Rounds 1701-1710: FIBEX frames all names list, ARXML frames names sorted list, NM session network state,
DBC messages IDs sorted list, scripts tags all list, LDF signals all names list,
SOME/IP methods total count, gateway rules all types list, ODX services total count, coverage history total runs count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1701: FIBEX frames all names list condensed summary ─────────────────

def test_can_fibex_frames_all_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1701/frames/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1702: ARXML frames names sorted list condensed summary ───────────────

def test_can_arxml_frames_names_sorted_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1702/frames/names/sorted/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1703: NM session network state condensed summary ────────────────────

def test_can_nm_session_network_state_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1703/network-state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1704: DBC messages IDs sorted list condensed summary ────────────────

def test_can_dbc_messages_ids_sorted_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1704/messages/ids/sorted/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1705: Scripts tags all list condensed summary ───────────────────────

def test_can_scripts_script_tags_all_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1705/tags/all/list/summary")
    assert r.status_code == 200


def test_can_scripts_script_tags_all_list_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1705/tags/all/list/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "tags" in data
    assert isinstance(data["tags"], list)


# ── Round 1706: LDF signals all names list condensed summary ──────────────────

def test_can_lin_signals_all_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1706/signals/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1707: SOME/IP methods total count condensed summary ─────────────────

def test_can_someip_methods_total_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1707/methods/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1708: Gateway rules all types list condensed summary ────────────────

def test_can_gateway_rules_all_types_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/all/types/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_all_types_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/all/types/list/summary")
    data = r.get_json()
    assert "rule_types" in data
    assert "count" in data
    assert isinstance(data["rule_types"], list)


# ── Round 1709: ODX services total count condensed summary ────────────────────

def test_can_odx_services_total_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1709/services/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1710: Coverage history total runs count condensed summary ───────────

def test_can_coverage_history_total_runs_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/total/runs/count/summary")
    assert r.status_code == 200


def test_can_coverage_history_total_runs_count_shape(client):
    r = client.get("/api/v1/can/coverage/history/total/runs/count/summary")
    data = r.get_json()
    assert "total_run_count" in data
    assert isinstance(data["total_run_count"], int)
