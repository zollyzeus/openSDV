"""Rounds 1761-1770: FIBEX ECU LIN connectors count, ARXML ECU signal groups count,
NM nodes ready count, DBC message comment value, scripts error count, LDF master node name,
SOME/IP service major version, gateway rules inactive count, ODX responses count,
coverage latest passed count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1761: FIBEX ECU LIN connectors count ───────────────────────────────

def test_can_fibex_ecu_connectors_lin_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1761/ecu/MyECU/connectors/lin/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1762: ARXML ECU signal groups count ─────────────────────────────────

def test_can_arxml_ecu_signal_groups_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1762/ecu/MyECU/signal-groups/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1763: NM nodes ready count ─────────────────────────────────────────

def test_can_nm_nodes_ready_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1763/nodes/ready/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1764: DBC message comment value ────────────────────────────────────

def test_can_dbc_message_comment_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1764/message/0x100/comment/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1765: Scripts error count value ────────────────────────────────────

def test_can_scripts_error_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1765/error/count/value/summary")
    assert r.status_code == 200


def test_can_scripts_error_count_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1765/error/count/value/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "error_count" in data


# ── Round 1766: LDF master node name value ───────────────────────────────────

def test_can_lin_master_node_name_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1766/master/node/name/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1767: SOME/IP service major version value ──────────────────────────

def test_can_someip_major_version_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1767/service/major-version/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1768: Gateway rules inactive count ─────────────────────────────────

def test_can_gateway_rules_inactive_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/inactive/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_inactive_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/inactive/count/summary")
    data = r.get_json()
    assert "rules_inactive_count" in data
    assert isinstance(data["rules_inactive_count"], int)


# ── Round 1769: ODX responses total count ────────────────────────────────────

def test_can_odx_responses_total_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1769/responses/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1770: Coverage latest passed count value ───────────────────────────

def test_can_coverage_latest_passed_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/passed/count/value/summary")
    assert r.status_code == 200


def test_can_coverage_latest_passed_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/passed/count/value/summary")
    data = r.get_json()
    assert "passed_count" in data
