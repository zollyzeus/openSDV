"""Rounds 1241-1250: ODX ECU-mems list, FIBEX FlexRay frames list, SOME/IP active list,
ARXML all frame names, NM all nodes detail, coverage total count,
DBC min-ID, scripts by-status, gateway all IDs, LDF frame names."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1241: ODX ECU-mems list condensed summary ──────────────────────────

def test_can_odx_ecu_mems_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1241/ecu-mems/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1242: FIBEX FlexRay frames list condensed summary ──────────────────

def test_can_fibex_flexray_frames_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1242/flexray-frames/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1243: SOME/IP active list condensed summary ────────────────────────

def test_can_someip_active_list_returns_200(client):
    r = client.get("/api/v1/can/someip/active/list/summary")
    assert r.status_code == 200


def test_can_someip_active_list_shape(client):
    r = client.get("/api/v1/can/someip/active/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "active_sids" in data
    assert isinstance(data["active_sids"], list)


# ── Round 1244: ARXML all frame names list condensed summary ─────────────────

def test_can_arxml_all_frame_names_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1244/frames/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1245: NM all nodes detail condensed summary ────────────────────────

def test_can_nm_nodes_all_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1245/nodes/all/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1246: Coverage total requirements count condensed summary ───────────

def test_can_coverage_requirements_total_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/requirements/total/count/summary")
    assert r.status_code == 200


def test_can_coverage_requirements_total_count_shape(client):
    r = client.get("/api/v1/can/coverage/requirements/total/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "run_id" in data
    assert isinstance(data["total"], int)


# ── Round 1247: DBC messages min ID condensed summary ────────────────────────

def test_can_dbc_messages_min_id_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1247/messages/min-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1248: Scripts runs by status list condensed summary ────────────────

def test_can_scripts_runs_by_status_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/by-status/list/summary")
    assert r.status_code == 200


def test_can_scripts_runs_by_status_shape(client):
    r = client.get("/api/v1/can/scripts/runs/by-status/list/summary")
    data = r.get_json()
    assert "by_status" in data
    assert "total" in data
    assert isinstance(data["by_status"], dict)


# ── Round 1249: Gateway all rule IDs list condensed summary ──────────────────

def test_can_gateway_all_ids_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/all/ids/list/summary")
    assert r.status_code == 200


def test_can_gateway_all_ids_shape(client):
    r = client.get("/api/v1/can/gateway/rules/all/ids/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "rule_ids" in data
    assert isinstance(data["rule_ids"], list)


# ── Round 1250: LDF frame names list condensed summary ───────────────────────

def test_can_lin_frame_names_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1250/frames/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
