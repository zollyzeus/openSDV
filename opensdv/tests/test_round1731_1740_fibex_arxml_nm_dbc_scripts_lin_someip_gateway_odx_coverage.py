"""Rounds 1731-1740: FIBEX ECU controllers count, ARXML ECU TX frames count, NM session coordinator ready,
DBC message length value, scripts is-running, LDF nodes all count,
SOME/IP service ID value, gateway rules with filter all count, ODX comparams all count, coverage latest score value."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1731: FIBEX ECU controllers count condensed summary ─────────────────

def test_can_fibex_ecu_controllers_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1731/ecu/MyECU/controllers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1732: ARXML ECU TX frames count condensed summary ───────────────────

def test_can_arxml_ecu_tx_frames_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1732/ecu/MyECU/tx-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1733: NM session coordinator ready condensed summary ────────────────

def test_can_nm_session_coordinator_ready_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1733/coordinator/ready/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1734: DBC message length value condensed summary ────────────────────

def test_can_dbc_message_length_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1734/message/0x100/length/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1735: Scripts is-running condensed summary ─────────────────────────

def test_can_scripts_script_is_running_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1735/is-running/summary")
    assert r.status_code == 200


def test_can_scripts_script_is_running_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1735/is-running/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "is_running" in data
    assert isinstance(data["is_running"], bool)


# ── Round 1736: LDF nodes all count condensed summary ─────────────────────────

def test_can_lin_nodes_all_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1736/nodes/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1737: SOME/IP service ID value condensed summary ────────────────────

def test_can_someip_service_id_value_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1737/service-id/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1738: Gateway rules with filter all count condensed summary ─────────

def test_can_gateway_rules_with_filter_all_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-filter/all/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_filter_all_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-filter/all/count/summary")
    data = r.get_json()
    assert "rules_with_filter_count" in data
    assert isinstance(data["rules_with_filter_count"], int)


# ── Round 1739: ODX comparams all count condensed summary ─────────────────────

def test_can_odx_comparams_all_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1739/comparams/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1740: Coverage latest score value condensed summary ─────────────────

def test_can_coverage_latest_score_value_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/score/value/summary")
    assert r.status_code == 200


def test_can_coverage_latest_score_value_shape(client):
    r = client.get("/api/v1/can/coverage/latest/score/value/summary")
    data = r.get_json()
    assert "score" in data
    assert "pass_rate" in data
