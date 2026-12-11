"""Tests for rounds 1961-1970 summary endpoints."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ── Round 1961: FIBEX PDU containers count ───────────────────────────────────

def test_fibex_pdu_containers_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/pdu-containers/count/summary")
    assert r.status_code == 404

def test_fibex_pdu_containers_count_ok(client):
    r = client.get("/api/v1/can/fibex/demo/pdu-containers/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "pdu_container_count" in d


# ── Round 1962: ARXML port-interfaces operations count ───────────────────────

def test_arxml_port_interfaces_operations_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/port-interfaces/operations/count/summary")
    assert r.status_code == 404

def test_arxml_port_interfaces_operations_count_ok(client):
    r = client.get("/api/v1/can/arxml/demo/port-interfaces/operations/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "port_interface_operation_count" in d


# ── Round 1963: NM nodes coordinator role count ───────────────────────────────

def test_nm_nodes_coordinator_role_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/coordinator-role/count/summary")
    assert r.status_code == 404

def test_nm_nodes_coordinator_role_count_ok(client):
    r = client.get("/api/v1/can/nm/demo/nodes/coordinator-role/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "coordinator_role_count" in d


# ── Round 1964: DBC messages max DLC value ───────────────────────────────────

def test_dbc_messages_max_dlc_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_dbc/messages/max-dlc/value/summary")
    assert r.status_code == 404

def test_dbc_messages_max_dlc_ok(client):
    r = client.get("/api/v1/can/dbc/demo/messages/max-dlc/value/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "max_dlc" in d


# ── Round 1965: Scripts runs latest duration value ────────────────────────────

def test_scripts_runs_latest_duration(client):
    r = client.get("/api/v1/can/scripts/runs/latest/duration/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "latest_duration_s" in d
    assert "run_count" in d


# ── Round 1966: LDF sporadic frames count ────────────────────────────────────

def test_ldf_sporadic_frames_count_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/frames/sporadic/count/summary")
    assert r.status_code == 404

def test_ldf_sporadic_frames_count_ok(client):
    r = client.get("/api/v1/can/ldf/demo/frames/sporadic/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "sporadic_frame_count" in d


# ── Round 1967: SOME/IP one-way methods count ────────────────────────────────

def test_someip_one_way_methods_count_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/methods/one-way/count/summary")
    assert r.status_code == 404

def test_someip_one_way_methods_count_ok(client):
    r = client.get("/api/v1/can/someip/demo/methods/one-way/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "one_way_method_count" in d


# ── Round 1968: Gateway rules with routing count ──────────────────────────────

def test_gateway_rules_routing_count(client):
    r = client.get("/api/v1/can/gateway/rules/with-routing/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_routing_count" in d
    assert "total_rules" in d


# ── Round 1969: ODX param codecs count ───────────────────────────────────────

def test_odx_param_codecs_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/params/codecs/count/summary")
    assert r.status_code == 404

def test_odx_param_codecs_count_ok(client):
    r = client.get("/api/v1/can/odx/demo/params/codecs/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "param_codec_count" in d


# ── Round 1970: Coverage suites total count ───────────────────────────────────

def test_coverage_suites_total_count(client):
    r = client.get("/api/v1/can/coverage/suites/total/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "total_suite_count" in d
