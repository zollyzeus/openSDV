"""Rounds 1811-1820: FIBEX clusters ECU count, ARXML SWCs total port count,
NM nodes partial-net count, DBC signals mux count, scripts total duration,
LDF event-triggered frames count, SOME/IP interface versions list, gateway
bidirectional-with-filter count, ODX data-params count, coverage avg pass-rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1811: FIBEX clusters ECU count ─────────────────────────────────────

def test_can_fibex_clusters_ecu_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1811/clusters/ecu-count/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1812: ARXML SWCs total port count ───────────────────────────────────

def test_can_arxml_swcs_port_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1812/swcs/port-count/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1813: NM nodes partial-net count ────────────────────────────────────

def test_can_nm_nodes_partial_net_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1813/nodes/partial-net/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1814: DBC signals mux count ────────────────────────────────────────

def test_can_dbc_signals_mux_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1814/signals/mux-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1815: Scripts total duration value ──────────────────────────────────

def test_can_scripts_total_duration_returns_200(client):
    r = client.get("/api/v1/can/scripts/all/total-duration/value/summary")
    assert r.status_code == 200


def test_can_scripts_total_duration_shape(client):
    r = client.get("/api/v1/can/scripts/all/total-duration/value/summary")
    data = r.get_json()
    assert "total_duration_seconds" in data
    assert "run_count" in data


# ── Round 1816: LIN event-triggered frames count ──────────────────────────────

def test_can_lin_event_triggered_frames_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1816/frames/event-triggered/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1817: SOME/IP interface versions list ───────────────────────────────

def test_can_someip_interface_versions_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1817/interface-versions/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1818: Gateway bidirectional with-filter count ───────────────────────

def test_can_gateway_bidirectional_with_filter_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/bidirectional/with-filter/count/summary")
    assert r.status_code == 200


def test_can_gateway_bidirectional_with_filter_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/bidirectional/with-filter/count/summary")
    data = r.get_json()
    assert "bidirectional_rules_with_filter_count" in data
    assert isinstance(data["bidirectional_rules_with_filter_count"], int)


# ── Round 1819: ODX data-params count ────────────────────────────────────────

def test_can_odx_data_params_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1819/data-params/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1820: Coverage history avg pass-rate value ──────────────────────────

def test_can_coverage_avg_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/avg-pass-rate/value/summary")
    assert r.status_code == 200


def test_can_coverage_avg_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/history/avg-pass-rate/value/summary")
    data = r.get_json()
    assert "avg_pass_rate" in data
    assert "run_count" in data
