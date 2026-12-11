"""Rounds 1681-1690: FIBEX PDU signals names list, ARXML signal initial value, NM nodes error count,
DBC signal min value data, scripts last run duration value, LDF master time base,
SOME/IP methods names sorted list, gateway rules enabled all count, ODX service status, coverage history runs failed count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1681: FIBEX PDU signals names list condensed summary ────────────────

def test_can_fibex_pdu_signals_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1681/pdu/MyPDU/signals/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1682: ARXML signal initial value condensed summary ──────────────────

def test_can_arxml_signal_initial_value_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1682/signal/MySig/initial-value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1683: NM session nodes error count condensed summary ────────────────

def test_can_nm_nodes_error_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1683/nodes/error/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1684: DBC signal min value data condensed summary ───────────────────

def test_can_dbc_signal_min_value_data_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1684/signal/MySig/min-value/data/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1685: Scripts last run duration value condensed summary ─────────────

def test_can_scripts_script_last_run_duration_value_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1685/last-run/duration/value/summary")
    assert r.status_code == 200


def test_can_scripts_script_last_run_duration_value_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1685/last-run/duration/value/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "duration" in data
    assert "run_id" in data


# ── Round 1686: LDF master time base condensed summary ───────────────────────

def test_can_lin_master_time_base_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1686/master/time-base/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1687: SOME/IP methods names sorted list condensed summary ───────────

def test_can_someip_methods_names_sorted_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1687/methods/names/sorted/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1688: Gateway rules enabled all count condensed summary ─────────────

def test_can_gateway_rules_enabled_all_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/all/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_enabled_all_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/all/count/summary")
    data = r.get_json()
    assert "enabled_rule_count" in data
    assert isinstance(data["enabled_rule_count"], int)


# ── Round 1689: ODX service status condensed summary ─────────────────────────

def test_can_odx_service_status_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1689/service/MySvc/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1690: Coverage history runs failed count condensed summary ──────────

def test_can_coverage_history_runs_failed_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/failed/count/summary")
    assert r.status_code == 200


def test_can_coverage_history_runs_failed_count_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/failed/count/summary")
    data = r.get_json()
    assert "failed_run_count" in data
    assert isinstance(data["failed_run_count"], int)
