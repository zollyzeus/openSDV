"""Rounds 1341-1350: FIBEX frame signal names list, ARXML total signals count, NM cycle seconds,
DBC message ID list, scripts total count, LDF total frames count, SOME/IP port,
gateway disabled list, ODX DTC codes list, coverage failed req names."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1341: FIBEX frame signal names list condensed summary ───────────────

def test_can_fibex_frame_signals_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1341/frame/MyFrame/signals/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1342: ARXML total signals count condensed summary ──────────────────

def test_can_arxml_signals_total_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1342/signals/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1343: NM session cycle seconds condensed summary ───────────────────

def test_can_nm_cycle_seconds_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1343/cycle/seconds/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1344: DBC message ID list condensed summary ────────────────────────

def test_can_dbc_messages_id_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1344/messages/id/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1345: Scripts total count condensed summary ────────────────────────

def test_can_scripts_count_total_returns_200(client):
    r = client.get("/api/v1/can/scripts/count/total/summary")
    assert r.status_code == 200


def test_can_scripts_count_total_shape(client):
    r = client.get("/api/v1/can/scripts/count/total/summary")
    data = r.get_json()
    assert "total" in data
    assert isinstance(data["total"], int)


# ── Round 1346: LDF total frames count condensed summary ─────────────────────

def test_can_lin_total_frames_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1346/total/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1347: SOME/IP service port condensed summary ───────────────────────

def test_can_someip_port_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1347/port/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1348: Gateway disabled rules list condensed summary ─────────────────

def test_can_gateway_rules_disabled_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/disabled/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_disabled_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/disabled/list/summary")
    data = r.get_json()
    assert "disabled_rule_ids" in data
    assert "count" in data
    assert isinstance(data["disabled_rule_ids"], list)


# ── Round 1349: ODX DTC codes list condensed summary ─────────────────────────

def test_can_odx_dtcs_codes_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1349/dtcs/codes/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1350: Coverage failed req names condensed summary ──────────────────

def test_can_coverage_fail_names_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/fail/names/summary")
    assert r.status_code == 200


def test_can_coverage_fail_names_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/fail/names/summary")
    data = r.get_json()
    assert "names" in data
    assert "count" in data
    assert isinstance(data["names"], list)
