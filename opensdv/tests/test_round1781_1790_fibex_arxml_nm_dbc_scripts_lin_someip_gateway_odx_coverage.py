"""Rounds 1781-1790: FIBEX cluster frame count, ARXML signal init value, NM coordinator count,
DBC signals with min/max count, scripts tag count, LDF slave count, SOME/IP interface version,
gateway rules with priority count, ODX state charts count, coverage history all run IDs list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1781: FIBEX cluster frame count ────────────────────────────────────

def test_can_fibex_cluster_frames_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1781/cluster/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1782: ARXML signal init value ──────────────────────────────────────

def test_can_arxml_signal_init_value_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1782/signal/VehicleSpeed/init-value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1783: NM coordinator count ─────────────────────────────────────────

def test_can_nm_nodes_coordinator_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1783/nodes/coordinator/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1784: DBC signals with min/max count ───────────────────────────────

def test_can_dbc_signals_with_minmax_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1784/signals/with-minmax/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1785: Scripts tag count ────────────────────────────────────────────

def test_can_scripts_tags_specific_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1785/tags/specific/count/summary")
    assert r.status_code == 200


def test_can_scripts_tags_specific_count_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1785/tags/specific/count/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "tag_count" in data
    assert isinstance(data["tag_count"], int)


# ── Round 1786: LDF slave node count ─────────────────────────────────────────

def test_can_lin_nodes_slave_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1786/nodes/slave/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1787: SOME/IP interface version value ───────────────────────────────

def test_can_someip_interface_version_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1787/interface-version/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1788: Gateway rules with priority count ─────────────────────────────

def test_can_gateway_rules_with_priority_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-priority/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_priority_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-priority/count/summary")
    data = r.get_json()
    assert "rules_with_priority_count" in data
    assert isinstance(data["rules_with_priority_count"], int)


# ── Round 1789: ODX state charts count ───────────────────────────────────────

def test_can_odx_state_charts_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1789/state-charts/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1790: Coverage history all run IDs list ────────────────────────────

def test_can_coverage_history_all_ids_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/all-ids/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_all_ids_list_shape(client):
    r = client.get("/api/v1/can/coverage/history/all-ids/list/summary")
    data = r.get_json()
    assert "run_ids" in data
    assert "count" in data
    assert isinstance(data["run_ids"], list)
