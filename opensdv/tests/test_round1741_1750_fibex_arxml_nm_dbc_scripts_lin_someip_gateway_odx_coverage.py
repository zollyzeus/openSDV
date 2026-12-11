"""Rounds 1741-1750: FIBEX ECU connectors total count, ARXML ECU mapped signals count, NM nodes init count,
DBC message sender value, scripts is-enabled, LDF schedule tables count,
SOME/IP fire-forget methods count, gateway rules without filter count, ODX base variants count, coverage latest status value."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1741: FIBEX ECU connectors total count condensed summary ────────────

def test_can_fibex_ecu_connectors_total_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1741/ecu/MyECU/connectors/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1742: ARXML ECU mapped signals count condensed summary ───────────────

def test_can_arxml_ecu_mapped_signals_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1742/ecu/MyECU/mapped-signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1743: NM session nodes init count condensed summary ─────────────────

def test_can_nm_nodes_init_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1743/nodes/init/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1744: DBC message sender value condensed summary ────────────────────

def test_can_dbc_message_sender_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1744/message/0x100/sender/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1745: Scripts is-enabled condensed summary ─────────────────────────

def test_can_scripts_script_is_enabled_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1745/is-enabled/summary")
    assert r.status_code == 200


def test_can_scripts_script_is_enabled_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1745/is-enabled/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "enabled" in data


# ── Round 1746: LDF schedule tables count condensed summary ───────────────────

def test_can_lin_schedule_tables_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1746/schedule-tables/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1747: SOME/IP fire-and-forget methods count condensed summary ───────

def test_can_someip_fire_forget_methods_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1747/fire-forget/methods/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1748: Gateway rules without filter count condensed summary ──────────

def test_can_gateway_rules_without_filter_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/without-filter/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_without_filter_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/without-filter/count/summary")
    data = r.get_json()
    assert "rules_without_filter_count" in data
    assert isinstance(data["rules_without_filter_count"], int)


# ── Round 1749: ODX base variants count condensed summary ─────────────────────

def test_can_odx_base_variants_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1749/base-variants/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1750: Coverage latest status value condensed summary ────────────────

def test_can_coverage_latest_status_value_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/status/value/summary")
    assert r.status_code == 200


def test_can_coverage_latest_status_value_shape(client):
    r = client.get("/api/v1/can/coverage/latest/status/value/summary")
    data = r.get_json()
    assert "status" in data
    assert "run_id" in data
