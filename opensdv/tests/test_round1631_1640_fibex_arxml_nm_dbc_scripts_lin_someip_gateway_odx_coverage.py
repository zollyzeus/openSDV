"""Rounds 1631-1640: FIBEX PDUs all count, ARXML frames all total count, NM repeat message time value,
DBC message signals total count, scripts script tags list, LDF encoding types count,
SOME/IP client ID value, gateway rules with-condition count, ODX comparams all names list, coverage latest requirements total."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1631: FIBEX PDUs all count condensed summary ───────────────────────

def test_can_fibex_pdus_all_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1631/pdus/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1632: ARXML frames all total count condensed summary ────────────────

def test_can_arxml_frames_all_total_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1632/frames/all/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1633: NM session repeat message time value condensed summary ────────

def test_can_nm_repeat_message_time_value_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1633/repeat-message-time/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1634: DBC message signals total count condensed summary ─────────────

def test_can_dbc_message_signals_total_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1634/message/100/signals/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1635: Scripts script tags list condensed summary ───────────────────

def test_can_scripts_script_tags_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1635/tags/list/summary")
    assert r.status_code == 200


def test_can_scripts_script_tags_list_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1635/tags/list/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "tags" in data
    assert "count" in data
    assert isinstance(data["tags"], list)


# ── Round 1636: LDF encoding types count condensed summary ───────────────────

def test_can_lin_encoding_types_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1636/encoding/types/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1637: SOME/IP client ID value condensed summary ────────────────────

def test_can_someip_client_id_value_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1637/client-id/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1638: Gateway rules with-condition count condensed summary ──────────

def test_can_gateway_rules_with_condition_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-condition/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_condition_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-condition/count/summary")
    data = r.get_json()
    assert "with_condition_count" in data
    assert "total" in data
    assert isinstance(data["with_condition_count"], int)


# ── Round 1639: ODX comparams all names list condensed summary ────────────────

def test_can_odx_comparams_all_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1639/comparams/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1640: Coverage latest requirements total condensed summary ──────────

def test_can_coverage_latest_requirements_total_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/total/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_total_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/total/summary")
    data = r.get_json()
    assert "total" in data
    assert "run_id" in data
