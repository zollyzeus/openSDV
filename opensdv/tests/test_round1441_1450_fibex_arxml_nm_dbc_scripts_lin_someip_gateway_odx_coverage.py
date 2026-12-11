"""Rounds 1441-1450: FIBEX ECUs detail list, ARXML signals max bit length, NM last state,
DBC signals detail list, script enabled flag, LDF signals detail list,
SOME/IP events detail list, gateway transforms count, ODX tables detail list, coverage history timestamps."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1441: FIBEX ECUs detail list condensed summary ─────────────────────

def test_can_fibex_ecus_detail_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1441/ecus/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1442: ARXML signals max bit length condensed summary ────────────────

def test_can_arxml_signals_max_bit_length_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1442/signals/max-bit-length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1443: NM session last state condensed summary ──────────────────────

def test_can_nm_last_state_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1443/last-state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1444: DBC signals detail list condensed summary ────────────────────

def test_can_dbc_signals_detail_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1444/signals/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1445: Script enabled flag condensed summary ────────────────────────

def test_can_scripts_enabled_returns_200(client):
    r = client.get("/api/v1/can/scripts/no_such_1445/enabled/summary")
    assert r.status_code == 200


def test_can_scripts_enabled_shape(client):
    r = client.get("/api/v1/can/scripts/no_such_1445/enabled/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "enabled" in data


# ── Round 1446: LDF signals detail list condensed summary ────────────────────

def test_can_lin_signals_detail_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1446/signals/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1447: SOME/IP events detail list condensed summary ──────────────────

def test_can_someip_events_detail_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1447/events/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1448: Gateway transforms count condensed summary ───────────────────

def test_can_gateway_transforms_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/transforms/count/summary")
    assert r.status_code == 200


def test_can_gateway_transforms_count_shape(client):
    r = client.get("/api/v1/can/gateway/transforms/count/summary")
    data = r.get_json()
    assert "transform_count" in data
    assert isinstance(data["transform_count"], int)


# ── Round 1449: ODX tables detail list condensed summary ─────────────────────

def test_can_odx_tables_detail_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1449/tables/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1450: Coverage history run timestamps list condensed summary ────────

def test_can_coverage_history_run_timestamps_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/run/timestamps/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_run_timestamps_list_shape(client):
    r = client.get("/api/v1/can/coverage/history/run/timestamps/list/summary")
    data = r.get_json()
    assert "timestamps" in data
    assert "count" in data
    assert isinstance(data["timestamps"], list)
