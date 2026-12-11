"""Rounds 1751-1760: FIBEX ECU CAN connectors count, ARXML ECU PDUs count, NM nodes busoff count,
DBC message cycle-time value, scripts last-modified value, LDF schedule table names list,
SOME/IP event-handler methods count, gateway rules enabled-active count, ODX requests count,
coverage history latest timestamp."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1751: FIBEX ECU CAN connectors count ───────────────────────────────

def test_can_fibex_ecu_connectors_can_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1751/ecu/MyECU/connectors/can/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1752: ARXML ECU PDUs count ─────────────────────────────────────────

def test_can_arxml_ecu_pdus_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1752/ecu/MyECU/pdus/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1753: NM nodes bus-off count ───────────────────────────────────────

def test_can_nm_nodes_busoff_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1753/nodes/busoff/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1754: DBC message cycle-time value ─────────────────────────────────

def test_can_dbc_message_cycle_time_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1754/message/0x100/cycle-time/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1755: Scripts last-modified value ───────────────────────────────────

def test_can_scripts_last_modified_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1755/last-modified/value/summary")
    assert r.status_code == 200


def test_can_scripts_last_modified_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1755/last-modified/value/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "last_modified" in data


# ── Round 1756: LDF schedule table names list ─────────────────────────────────

def test_can_lin_schedule_tables_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1756/schedule-tables/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1757: SOME/IP event-handler methods count ──────────────────────────

def test_can_someip_event_handler_methods_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1757/event-handler/methods/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1758: Gateway rules enabled active count ───────────────────────────

def test_can_gateway_rules_enabled_active_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/active/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_enabled_active_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/active/count/summary")
    data = r.get_json()
    assert "rules_enabled_active_count" in data
    assert isinstance(data["rules_enabled_active_count"], int)


# ── Round 1759: ODX requests total count ─────────────────────────────────────

def test_can_odx_requests_total_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1759/requests/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1760: Coverage history latest timestamp ────────────────────────────

def test_can_coverage_history_latest_timestamp_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/latest/timestamp/value/summary")
    assert r.status_code == 200


def test_can_coverage_history_latest_timestamp_shape(client):
    r = client.get("/api/v1/can/coverage/history/latest/timestamp/value/summary")
    data = r.get_json()
    assert "timestamp" in data
