"""Rounds 1661-1670: FIBEX PDU name, ARXML signal max value, NM nodes sleeping count,
DBC signal factor value, scripts last run end time, LDF frame publishing node,
SOME/IP instance ID value, gateway rules names list, ODX service audience, coverage history runs pass rates list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1661: FIBEX PDU name condensed summary ─────────────────────────────

def test_can_fibex_pdu_name_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1661/pdu/MyPDU/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1662: ARXML signal max value condensed summary ─────────────────────

def test_can_arxml_signal_max_value_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1662/signal/MySig/max-value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1663: NM session nodes sleeping count condensed summary ─────────────

def test_can_nm_nodes_sleeping_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1663/nodes/sleeping/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1664: DBC signal factor value condensed summary ────────────────────

def test_can_dbc_signal_factor_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1664/signal/MySig/factor/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1665: Scripts last run end time condensed summary ──────────────────

def test_can_scripts_script_last_run_end_time_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1665/last-run/end-time/summary")
    assert r.status_code == 200


def test_can_scripts_script_last_run_end_time_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1665/last-run/end-time/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "end_time" in data
    assert "run_id" in data


# ── Round 1666: LDF frame publishing node condensed summary ──────────────────

def test_can_lin_frame_publishing_node_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1666/frame/MyFrame/publishing-node/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1667: SOME/IP instance ID value condensed summary ──────────────────

def test_can_someip_instance_id_value_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1667/instance-id/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1668: Gateway rules names list condensed summary ───────────────────

def test_can_gateway_rules_names_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/names/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_names_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/names/list/summary")
    data = r.get_json()
    assert "rule_names" in data
    assert "count" in data
    assert isinstance(data["rule_names"], list)


# ── Round 1669: ODX service audience condensed summary ───────────────────────

def test_can_odx_service_audience_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1669/service/MySvc/audience/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1670: Coverage history runs pass rates list condensed summary ────────

def test_can_coverage_history_runs_pass_rates_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/pass-rates/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_runs_pass_rates_list_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/pass-rates/list/summary")
    data = r.get_json()
    assert "runs" in data
    assert "count" in data
    assert isinstance(data["runs"], list)
