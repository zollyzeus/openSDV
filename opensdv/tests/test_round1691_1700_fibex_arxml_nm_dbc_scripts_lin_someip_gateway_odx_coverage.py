"""Rounds 1691-1700: FIBEX PDU ID, ARXML signal unit, NM nodes offline total count,
DBC signal byte order, scripts last run return value, LDF master jitter,
SOME/IP events total count, gateway rules disabled all count, ODX service short name, coverage history runs passed count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1691: FIBEX PDU ID condensed summary ────────────────────────────────

def test_can_fibex_pdu_id_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1691/pdu/MyPDU/id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1692: ARXML signal unit condensed summary ───────────────────────────

def test_can_arxml_signal_unit_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1692/signal/MySig/unit/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1693: NM session nodes offline total count condensed summary ─────────

def test_can_nm_nodes_offline_total_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1693/nodes/offline/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1694: DBC signal byte order condensed summary ───────────────────────

def test_can_dbc_signal_byte_order_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1694/signal/MySig/byte-order/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1695: Scripts last run return value condensed summary ───────────────

def test_can_scripts_script_last_run_return_value_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1695/last-run/return-value/summary")
    assert r.status_code == 200


def test_can_scripts_script_last_run_return_value_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1695/last-run/return-value/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "return_value" in data
    assert "run_id" in data


# ── Round 1696: LDF master jitter condensed summary ──────────────────────────

def test_can_lin_master_jitter_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1696/master/jitter/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1697: SOME/IP events total count condensed summary ──────────────────

def test_can_someip_events_total_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1697/events/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1698: Gateway rules disabled all count condensed summary ────────────

def test_can_gateway_rules_disabled_all_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/disabled/all/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_disabled_all_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/disabled/all/count/summary")
    data = r.get_json()
    assert "disabled_rule_count" in data
    assert isinstance(data["disabled_rule_count"], int)


# ── Round 1699: ODX service short name condensed summary ─────────────────────

def test_can_odx_service_short_name_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1699/service/MySvc/short-name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1700: Coverage history runs passed count condensed summary ──────────

def test_can_coverage_history_runs_passed_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/passed/count/summary")
    assert r.status_code == 200


def test_can_coverage_history_runs_passed_count_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/passed/count/summary")
    data = r.get_json()
    assert "passed_run_count" in data
    assert isinstance(data["passed_run_count"], int)
