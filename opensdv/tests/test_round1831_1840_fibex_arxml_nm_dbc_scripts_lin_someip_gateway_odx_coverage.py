"""Rounds 1831-1840: FIBEX coding-refs count, ARXML triggers count,
NM channels count, DBC unique senders count, scripts error-codes list,
LIN signals publishers count, SOME/IP unreliable-methods count, gateway
rules-with-dest-network count, ODX state-machines count, coverage min pass-rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1831: FIBEX coding refs count ──────────────────────────────────────

def test_can_fibex_coding_refs_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1831/coding-refs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1832: ARXML triggers count ─────────────────────────────────────────

def test_can_arxml_triggers_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1832/triggers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1833: NM channels count ────────────────────────────────────────────

def test_can_nm_channels_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1833/channels/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1834: DBC unique senders count ─────────────────────────────────────

def test_can_dbc_unique_senders_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1834/signals/unique-senders/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1835: Scripts error-codes list ─────────────────────────────────────

def test_can_scripts_error_codes_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/all/error-codes/list/summary")
    assert r.status_code == 200


def test_can_scripts_error_codes_list_shape(client):
    r = client.get("/api/v1/can/scripts/all/error-codes/list/summary")
    data = r.get_json()
    assert "error_codes" in data
    assert isinstance(data["error_codes"], list)
    assert "count" in data


# ── Round 1836: LIN signals publishers count ─────────────────────────────────

def test_can_lin_signals_publishers_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1836/signals/publishers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1837: SOME/IP unreliable methods count ─────────────────────────────

def test_can_someip_unreliable_methods_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1837/unreliable-methods/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1838: Gateway rules with dest network count ────────────────────────

def test_can_gateway_rules_with_dest_network_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-dest-network/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_dest_network_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-dest-network/count/summary")
    data = r.get_json()
    assert "rules_with_dest_network_count" in data
    assert isinstance(data["rules_with_dest_network_count"], int)


# ── Round 1839: ODX state machines count ─────────────────────────────────────

def test_can_odx_state_machines_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1839/state-machines/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1840: Coverage history min pass-rate value ─────────────────────────

def test_can_coverage_min_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/min-pass-rate/value/summary")
    assert r.status_code == 200


def test_can_coverage_min_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/min-pass-rate/value/summary")
    data = r.get_json()
    assert "min_pass_rate" in data
    assert "run_count" in data
