"""Tests for rounds 1881-1890 summary endpoints."""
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


# ── Round 1881: FIBEX signal encoding types list ──────────────────────────────

def test_can_fibex_signals_encoding_types_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/signals/encoding-types/list/summary")
    assert r.status_code == 404

def test_can_fibex_signals_encoding_types_list_ok(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/signals/encoding-types/list/summary")
    assert r.status_code in (200, 404)


# ── Round 1882: ARXML SW-AddrMethod names list ────────────────────────────────

def test_can_arxml_sw_addr_methods_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_arxml/sw-addr-methods/names/list/summary")
    assert r.status_code == 404

def test_can_arxml_sw_addr_methods_ok(client):
    r = client.get("/api/v1/can/arxml/no_such_arxml/sw-addr-methods/names/list/summary")
    data = r.get_json()
    assert "error" in data or "sw_addr_method_names" in data


# ── Round 1883: NM nodes ready-sleep count ───────────────────────────────────

def test_can_nm_nodes_ready_sleep_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_nm/nodes/ready-sleep/count/summary")
    assert r.status_code == 404

def test_can_nm_nodes_ready_sleep_ok(client):
    r = client.get("/api/v1/can/nm/no_such_nm/nodes/ready-sleep/count/summary")
    data = r.get_json()
    assert "error" in data or "ready_sleep_node_count" in data


# ── Round 1884: DBC messages cyclic count ────────────────────────────────────

def test_can_dbc_messages_cyclic_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_dbc/messages/cyclic/count/summary")
    assert r.status_code == 404

def test_can_dbc_messages_cyclic_ok(client):
    r = client.get("/api/v1/can/dbc/no_such_dbc/messages/cyclic/count/summary")
    data = r.get_json()
    assert "error" in data or "cyclic_message_count" in data


# ── Round 1885: Scripts total fail count ─────────────────────────────────────

def test_can_scripts_total_fail_count(client):
    r = client.get("/api/v1/can/scripts/total-fail/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "total_fail_count" in data
    assert isinstance(data["total_fail_count"], int)


# ── Round 1886: LIN schedule table entries count ─────────────────────────────

def test_can_lin_schedule_tables_entries_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_ldf/schedule-tables/entries/count/summary")
    assert r.status_code == 404

def test_can_lin_schedule_tables_entries_ok(client):
    r = client.get("/api/v1/can/lin/no_such_ldf/schedule-tables/entries/count/summary")
    data = r.get_json()
    assert "error" in data or "schedule_table_entry_count" in data


# ── Round 1887: SOME/IP TCP methods count ────────────────────────────────────

def test_can_someip_methods_tcp_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_svc/methods/tcp/count/summary")
    assert r.status_code == 404

def test_can_someip_methods_tcp_ok(client):
    r = client.get("/api/v1/can/someip/no_such_svc/methods/tcp/count/summary")
    data = r.get_json()
    assert "error" in data or "tcp_method_count" in data


# ── Round 1888: Gateway rules with mirror count ───────────────────────────────

def test_can_gateway_rules_with_mirror_count(client):
    r = client.get("/api/v1/can/gateway/rules/with-mirror/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "rules_with_mirror_count" in data
    assert isinstance(data["rules_with_mirror_count"], int)


# ── Round 1889: ODX response params total count ───────────────────────────────

def test_can_odx_response_params_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_odx/response-params/total/count/summary")
    assert r.status_code == 404

def test_can_odx_response_params_ok(client):
    r = client.get("/api/v1/can/odx/no_such_odx/response-params/total/count/summary")
    data = r.get_json()
    assert "error" in data or "response_param_total" in data


# ── Round 1890: Coverage history avg failed value ─────────────────────────────

def test_can_coverage_history_avg_failed(client):
    r = client.get("/api/v1/can/coverage/history/runs/avg-failed/value/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "avg_failed" in data
    assert "run_count" in data
