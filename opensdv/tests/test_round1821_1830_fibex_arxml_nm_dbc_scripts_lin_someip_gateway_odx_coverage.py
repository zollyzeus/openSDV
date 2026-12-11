"""Rounds 1821-1830: FIBEX signal-groups count, ARXML runnables count,
NM network-id value, DBC signals-with-receiver count, scripts pass-rate value,
LIN unconditional-frames count, SOME/IP reliable-methods count, gateway
rules-with-source-network count, ODX diag-layers count, coverage latest run-name."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1821: FIBEX signal groups count ────────────────────────────────────

def test_can_fibex_signal_groups_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1821/signal-groups/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1822: ARXML runnables count ────────────────────────────────────────

def test_can_arxml_runnables_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1822/runnables/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1823: NM network-id value ──────────────────────────────────────────

def test_can_nm_network_id_value_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1823/network-id/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1824: DBC signals with receiver count ───────────────────────────────

def test_can_dbc_signals_with_receiver_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1824/signals/with-receiver/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1825: Scripts pass-rate value ──────────────────────────────────────

def test_can_scripts_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/scripts/pass-rate/value/summary")
    assert r.status_code == 200


def test_can_scripts_pass_rate_shape(client):
    r = client.get("/api/v1/can/scripts/pass-rate/value/summary")
    data = r.get_json()
    assert "pass_rate" in data
    assert "total" in data


# ── Round 1826: LIN unconditional frames count ────────────────────────────────

def test_can_lin_unconditional_frames_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1826/unconditional-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1827: SOME/IP reliable methods count ───────────────────────────────

def test_can_someip_reliable_methods_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1827/reliable-methods/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1828: Gateway rules with source network count ───────────────────────

def test_can_gateway_rules_with_source_network_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-source-network/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_source_network_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-source-network/count/summary")
    data = r.get_json()
    assert "rules_with_source_network_count" in data
    assert isinstance(data["rules_with_source_network_count"], int)


# ── Round 1829: ODX diag layers count ────────────────────────────────────────

def test_can_odx_diag_layers_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1829/diag-layers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1830: Coverage latest run name value ────────────────────────────────

def test_can_coverage_latest_run_name_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run-name/value/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_name_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run-name/value/summary")
    data = r.get_json()
    assert "run_name" in data
