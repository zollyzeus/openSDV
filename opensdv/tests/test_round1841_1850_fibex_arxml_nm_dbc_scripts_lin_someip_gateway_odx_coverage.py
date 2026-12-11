"""Rounds 1841-1850: FIBEX PDU-instances count, ARXML data-elements count,
NM PNCs count, DBC signal start-bit value, scripts latest tag, LDF master-responses
count, SOME/IP event-group subscribers count, gateway rules-with-priority list,
ODX ECU variant names list, coverage max pass-rate value."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1841: FIBEX PDU instances count ────────────────────────────────────

def test_can_fibex_pdu_instances_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1841/pdu-instances/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1842: ARXML data elements count ────────────────────────────────────

def test_can_arxml_data_elements_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1842/data-elements/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1843: NM PNC count ─────────────────────────────────────────────────

def test_can_nm_pncs_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1843/pncs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1844: DBC signal start-bit value ───────────────────────────────────

def test_can_dbc_signal_start_bit_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1844/message/100/signal/speed/start-bit/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1845: Scripts latest tag value ─────────────────────────────────────

def test_can_scripts_latest_tag_returns_200(client):
    r = client.get("/api/v1/can/scripts/latest/tag/value/summary")
    assert r.status_code == 200


def test_can_scripts_latest_tag_shape(client):
    r = client.get("/api/v1/can/scripts/latest/tag/value/summary")
    data = r.get_json()
    assert "tag" in data
    assert "all_tags" in data


# ── Round 1846: LIN master responses count ───────────────────────────────────

def test_can_lin_master_responses_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1846/master-responses/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1847: SOME/IP event group subscribers count ────────────────────────

def test_can_someip_event_group_subscribers_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1847/event-groups/subscribers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1848: Gateway rules with priority list ──────────────────────────────

def test_can_gateway_rules_with_priority_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-priority/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_priority_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-priority/list/summary")
    data = r.get_json()
    assert "rules_with_priority" in data
    assert isinstance(data["rules_with_priority"], list)
    assert "count" in data


# ── Round 1849: ODX ECU variant names list ───────────────────────────────────

def test_can_odx_ecu_variants_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1849/ecu-variants/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1850: Coverage history max pass-rate value ─────────────────────────

def test_can_coverage_max_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/max-pass-rate/value/summary")
    assert r.status_code == 200


def test_can_coverage_max_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/max-pass-rate/value/summary")
    data = r.get_json()
    assert "max_pass_rate" in data
    assert "run_count" in data
