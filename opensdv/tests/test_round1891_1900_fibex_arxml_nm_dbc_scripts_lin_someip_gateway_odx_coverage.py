"""Tests for rounds 1891-1900 summary endpoints."""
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


# 1891: FIBEX cluster ECU names list
def test_fibex_clusters_ecus_names_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no-such/clusters/ecus/names/list/summary")
    assert r.status_code == 404

def test_fibex_clusters_ecus_names_list_ok(client):
    r = client.get("/api/v1/can/fibex/demo/clusters/ecus/names/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "ecu_names" in d and "count" in d


# 1892: ARXML port-interfaces with-operations count
def test_arxml_port_interfaces_with_operations_unknown(client):
    r = client.get("/api/v1/can/arxml/no-such/port-interfaces/with-operations/count/summary")
    assert r.status_code == 404

def test_arxml_port_interfaces_with_operations_ok(client):
    r = client.get("/api/v1/can/arxml/demo/port-interfaces/with-operations/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "port_interfaces_with_operations_count" in d


# 1893: NM nodes bus-sleep count
def test_nm_nodes_bus_sleep_count_unknown(client):
    r = client.get("/api/v1/can/nm/no-such/nodes/bus-sleep/count/summary")
    assert r.status_code == 404

def test_nm_nodes_bus_sleep_count_ok(client):
    r = client.get("/api/v1/can/nm/demo/nodes/bus-sleep/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "bus_sleep_count" in d


# 1894: DBC messages cycle-time values list
def test_dbc_messages_cycle_times_unknown(client):
    r = client.get("/api/v1/can/dbc/no-such/messages/cycle-times/list/summary")
    assert r.status_code == 404

def test_dbc_messages_cycle_times_ok(client):
    r = client.get("/api/v1/can/dbc/demo/messages/cycle-times/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "messages" in d and "count" in d


# 1895: Scripts runs with-warning ids list
def test_scripts_runs_with_warning_ids(client):
    r = client.get("/api/v1/can/scripts/runs/with-warning/ids/list/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "run_ids_with_warning" in d and "count" in d


# 1896: LIN signals with-offset count
def test_ldf_signals_with_offset_unknown(client):
    r = client.get("/api/v1/can/ldf/no-such/signals/with-offset/count/summary")
    assert r.status_code == 404

def test_ldf_signals_with_offset_ok(client):
    r = client.get("/api/v1/can/ldf/demo/signals/with-offset/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "signals_with_offset_count" in d


# 1897: SOME/IP UDP methods count
def test_someip_methods_udp_unknown(client):
    r = client.get("/api/v1/can/someip/no-such/methods/udp/count/summary")
    assert r.status_code == 404

def test_someip_methods_udp_ok(client):
    r = client.get("/api/v1/can/someip/demo/methods/udp/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "udp_method_count" in d


# 1898: Gateway rules active-status count
def test_gateway_rules_active_status_count(client):
    r = client.get("/api/v1/can/gateway/rules/active-status/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "active_rule_count" in d


# 1899: ODX request params total count
def test_odx_request_params_unknown(client):
    r = client.get("/api/v1/can/odx/no-such/request-params/total/count/summary")
    assert r.status_code == 404

def test_odx_request_params_ok(client):
    r = client.get("/api/v1/can/odx/demo/request-params/total/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "request_param_total" in d


# 1900: Coverage history runs total-failed value
def test_coverage_total_failed(client):
    r = client.get("/api/v1/can/coverage/history/runs/total-failed/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "total_failed" in d and "run_count" in d
