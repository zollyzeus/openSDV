"""Rounds 1791-1800: FIBEX channel bus-type value, ARXML composition SWCs count,
NM nodes passive count, DBC signals-with-unit names list, scripts no-error ids list,
LDF slave node names list, SOME/IP service providers count, gateway rules with-logging count,
ODX physical dimensions count, coverage overall pass-rate value."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1791: FIBEX channel bus-type value ──────────────────────────────────

def test_can_fibex_channel_bus_type_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1791/channel/CAN0/bus-type/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1792: ARXML composition SWCs count ──────────────────────────────────

def test_can_arxml_composition_swcs_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1792/composition/swcs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1793: NM nodes passive count ───────────────────────────────────────

def test_can_nm_nodes_passive_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1793/nodes/passive/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1794: DBC signals with unit names list ──────────────────────────────

def test_can_dbc_signals_with_unit_names_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1794/signals/with-unit/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1795: Scripts no-error ids list ─────────────────────────────────────

def test_can_scripts_no_error_ids_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/no-error/all/ids/list/summary")
    assert r.status_code == 200


def test_can_scripts_no_error_ids_list_shape(client):
    r = client.get("/api/v1/can/scripts/no-error/all/ids/list/summary")
    data = r.get_json()
    assert "script_ids_no_error" in data
    assert isinstance(data["script_ids_no_error"], list)
    assert "count" in data


# ── Round 1796: LDF slave node names list ─────────────────────────────────────

def test_can_lin_slave_nodes_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1796/slave-nodes/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1797: SOME/IP service providers count ───────────────────────────────

def test_can_someip_providers_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1797/providers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1798: Gateway rules with-logging count ──────────────────────────────

def test_can_gateway_rules_with_logging_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-logging/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_logging_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-logging/count/summary")
    data = r.get_json()
    assert "rules_with_logging_count" in data
    assert isinstance(data["rules_with_logging_count"], int)


# ── Round 1799: ODX physical dimensions count ─────────────────────────────────

def test_can_odx_physical_dimensions_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1799/physical-dimensions/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1800: Coverage overall pass-rate value ──────────────────────────────

def test_can_coverage_overall_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/overall/pass-rate/value/summary")
    assert r.status_code == 200


def test_can_coverage_overall_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/overall/pass-rate/value/summary")
    data = r.get_json()
    assert "pass_rate" in data
    assert "run_count" in data
