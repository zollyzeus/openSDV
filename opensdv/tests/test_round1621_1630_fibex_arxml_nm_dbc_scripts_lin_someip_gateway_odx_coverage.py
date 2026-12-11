"""Rounds 1621-1630: FIBEX channel frames all count, ARXML ECUs names list, NM nodes names all list,
DBC message DLC value, scripts script runs all list, LDF frames all names list,
SOME/IP version detail, gateway rules all count, ODX service DTCs count, coverage latest run elapsed."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1621: FIBEX channel frames all count condensed summary ──────────────

def test_can_fibex_channel_frames_all_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1621/channel/MyChan/frames/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1622: ARXML ECUs names list condensed summary ──────────────────────

def test_can_arxml_ecus_names_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1622/ecus/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1623: NM session nodes names all list condensed summary ─────────────

def test_can_nm_nodes_names_all_list_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1623/nodes/names/all/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1624: DBC message DLC value condensed summary ──────────────────────

def test_can_dbc_message_dlc_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1624/message/100/dlc/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1625: Scripts script runs all list condensed summary ────────────────

def test_can_scripts_script_runs_all_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1625/runs/all/list/summary")
    assert r.status_code == 200


def test_can_scripts_script_runs_all_list_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1625/runs/all/list/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "runs" in data
    assert "count" in data
    assert isinstance(data["runs"], list)


# ── Round 1626: LDF frames all names list condensed summary ──────────────────

def test_can_lin_frames_all_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1626/frames/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1627: SOME/IP version detail condensed summary ─────────────────────

def test_can_someip_version_detail_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1627/version/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1628: Gateway rules all count condensed summary ────────────────────

def test_can_gateway_rules_all_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/all/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_all_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/all/count/summary")
    data = r.get_json()
    assert "count" in data
    assert isinstance(data["count"], int)


# ── Round 1629: ODX service DTCs count condensed summary ─────────────────────

def test_can_odx_service_dtcs_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1629/service/MySvc/dtcs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1630: Coverage latest run elapsed condensed summary ─────────────────

def test_can_coverage_latest_run_elapsed_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/elapsed/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_elapsed_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/elapsed/summary")
    data = r.get_json()
    assert "elapsed" in data
    assert "run_id" in data
