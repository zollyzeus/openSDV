"""Rounds 1611-1620: FIBEX frame signals all count, ARXML cluster name, NM nodes inactive total count,
DBC messages all count, scripts all total count, LDF master detail name,
SOME/IP methods IDs list, gateway rules protocol list, ODX services all count, coverage history runs IDs list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1611: FIBEX frame signals all count condensed summary ───────────────

def test_can_fibex_frame_signals_all_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1611/frame/MyFrame/signals/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1612: ARXML cluster name condensed summary ─────────────────────────

def test_can_arxml_cluster_name_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1612/cluster/MyCluster/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1613: NM session nodes inactive total count condensed summary ────────

def test_can_nm_nodes_inactive_total_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1613/nodes/inactive/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1614: DBC messages all count condensed summary ─────────────────────

def test_can_dbc_messages_all_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1614/messages/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1615: Scripts all total count condensed summary ────────────────────

def test_can_scripts_all_total_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/all/total/count/summary")
    assert r.status_code == 200


def test_can_scripts_all_total_count_shape(client):
    r = client.get("/api/v1/can/scripts/all/total/count/summary")
    data = r.get_json()
    assert "total" in data
    assert isinstance(data["total"], int)


# ── Round 1616: LDF master detail name condensed summary ─────────────────────

def test_can_lin_master_detail_name_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1616/master/detail/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1617: SOME/IP methods IDs list condensed summary ───────────────────

def test_can_someip_methods_ids_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1617/methods/ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1618: Gateway rules protocol list condensed summary ────────────────

def test_can_gateway_rules_protocol_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/protocol/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_protocol_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/protocol/list/summary")
    data = r.get_json()
    assert "protocols" in data
    assert "total" in data
    assert isinstance(data["protocols"], list)


# ── Round 1619: ODX services all count condensed summary ─────────────────────

def test_can_odx_services_all_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1619/services/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1620: Coverage history runs IDs list condensed summary ──────────────

def test_can_coverage_history_runs_ids_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/ids/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_runs_ids_list_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/ids/list/summary")
    data = r.get_json()
    assert "run_ids" in data
    assert "count" in data
    assert isinstance(data["run_ids"], list)
