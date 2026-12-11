"""Rounds 1431-1440: FIBEX frame PDU count, ARXML clusters detail list, NM is-coordinator,
DBC messages extended list, scripts runs failed list, LDF nodes names list,
SOME/IP instances count, gateway enabled detail list, ODX DTCs names list, coverage passed req count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1431: FIBEX frame PDU count condensed summary ──────────────────────

def test_can_fibex_frame_pdu_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1431/frame/MyFrame/pdu-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1432: ARXML clusters detail list condensed summary ─────────────────

def test_can_arxml_clusters_detail_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1432/clusters/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1433: NM session is-coordinator condensed summary ──────────────────

def test_can_nm_is_coordinator_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1433/is-coordinator/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1434: DBC messages extended list condensed summary ─────────────────

def test_can_dbc_messages_extended_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1434/messages/extended/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1435: Scripts runs failed list condensed summary ───────────────────

def test_can_scripts_runs_failed_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/failed/list/summary")
    assert r.status_code == 200


def test_can_scripts_runs_failed_list_shape(client):
    r = client.get("/api/v1/can/scripts/runs/failed/list/summary")
    data = r.get_json()
    assert "failed_runs" in data
    assert "count" in data
    assert isinstance(data["failed_runs"], list)


# ── Round 1436: LDF nodes names list condensed summary ───────────────────────

def test_can_lin_nodes_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1436/nodes/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1437: SOME/IP instances count condensed summary ─────────────────────

def test_can_someip_instances_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1437/instances/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1438: Gateway rules enabled detail list condensed summary ───────────

def test_can_gateway_rules_enabled_detail_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/detail/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_enabled_detail_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/detail/list/summary")
    data = r.get_json()
    assert "enabled_rules" in data
    assert "count" in data
    assert isinstance(data["enabled_rules"], list)


# ── Round 1439: ODX DTCs names list condensed summary ────────────────────────

def test_can_odx_dtcs_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1439/dtcs/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1440: Coverage latest requirements passed count condensed summary ───

def test_can_coverage_latest_requirements_passed_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/passed/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_passed_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/passed/count/summary")
    data = r.get_json()
    assert "passed_count" in data
    assert "total" in data
    assert "run_id" in data
    assert isinstance(data["passed_count"], int)
