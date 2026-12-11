"""Rounds 1801-1810: FIBEX frames-with-PDU count, ARXML port-interface names list,
NM nodes startup count, DBC messages-with-comment count, scripts with-tag count,
LDF signals with-init-value count, SOME/IP event-handlers count, gateway rules
with-timeout count, ODX data-object-props count, coverage latest total-tests value."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1801: FIBEX frames with PDU count ───────────────────────────────────

def test_can_fibex_frames_with_pdu_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1801/frames/with-pdu/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1802: ARXML port-interface names list ───────────────────────────────

def test_can_arxml_port_interfaces_names_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1802/port-interfaces/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1803: NM nodes startup count ───────────────────────────────────────

def test_can_nm_nodes_startup_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1803/nodes/startup/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1804: DBC messages with comment count ───────────────────────────────

def test_can_dbc_messages_with_comment_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1804/messages/with-comment/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1805: Scripts with-tag count ───────────────────────────────────────

def test_can_scripts_with_tag_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/with-tag/all/count/summary")
    assert r.status_code == 200


def test_can_scripts_with_tag_count_shape(client):
    r = client.get("/api/v1/can/scripts/with-tag/all/count/summary")
    data = r.get_json()
    assert "scripts_with_tag_count" in data
    assert isinstance(data["scripts_with_tag_count"], int)


# ── Round 1806: LDF signals with init value count ─────────────────────────────

def test_can_lin_signals_with_init_value_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1806/signals/with-init-value/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1807: SOME/IP event-handlers count ─────────────────────────────────

def test_can_someip_event_handlers_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1807/event-handlers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1808: Gateway rules with-timeout count ─────────────────────────────

def test_can_gateway_rules_with_timeout_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-timeout/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_timeout_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-timeout/count/summary")
    data = r.get_json()
    assert "rules_with_timeout_count" in data
    assert isinstance(data["rules_with_timeout_count"], int)


# ── Round 1809: ODX data-object-props count ───────────────────────────────────

def test_can_odx_data_object_props_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1809/data-object-props/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1810: Coverage latest total-tests value ─────────────────────────────

def test_can_coverage_latest_total_tests_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/latest/total-tests/value/summary")
    assert r.status_code == 200


def test_can_coverage_latest_total_tests_shape(client):
    r = client.get("/api/v1/can/coverage/history/latest/total-tests/value/summary")
    data = r.get_json()
    assert "total_tests" in data
    assert "run_id" in data
