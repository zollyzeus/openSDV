"""Rounds 1511-1520: FIBEX ECU connectors count, ARXML frames all receivers count, NM wait bus sleep time,
DBC signals unit list, scripts last run elapsed, LDF slaves detail list,
SOME/IP SD find time, gateway rules src-dst detail list, ODX DTCs all detail list, coverage history total count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1511: FIBEX ECU connectors count condensed summary ─────────────────

def test_can_fibex_ecu_connectors_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1511/ecu/MyEcu/connectors/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1512: ARXML frames all receivers count condensed summary ────────────

def test_can_arxml_frames_all_receivers_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1512/frames/all/receivers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1513: NM session wait bus sleep time condensed summary ──────────────

def test_can_nm_wait_bus_sleep_time_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1513/wait-bus-sleep-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1514: DBC signals unit list condensed summary ──────────────────────

def test_can_dbc_signals_unit_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1514/signals/unit/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1515: Scripts last run elapsed condensed summary ───────────────────

def test_can_scripts_runs_last_elapsed_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/elapsed/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_elapsed_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/elapsed/summary")
    data = r.get_json()
    assert "elapsed" in data
    assert "run_id" in data


# ── Round 1516: LDF slaves detail list condensed summary ─────────────────────

def test_can_lin_slaves_detail_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1516/slaves/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1517: SOME/IP SD find time condensed summary ───────────────────────

def test_can_someip_sd_find_time_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1517/sd/find-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1518: Gateway rules src-dst detail list condensed summary ───────────

def test_can_gateway_rules_src_dst_detail_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/src-dst/detail/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_src_dst_detail_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/src-dst/detail/list/summary")
    data = r.get_json()
    assert "rules" in data
    assert "count" in data
    assert isinstance(data["rules"], list)


# ── Round 1519: ODX DTCs all detail list condensed summary ───────────────────

def test_can_odx_dtcs_all_detail_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1519/dtcs/all/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1520: Coverage history total count condensed summary ────────────────

def test_can_coverage_history_total_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/total/count/summary")
    assert r.status_code == 200


def test_can_coverage_history_total_count_shape(client):
    r = client.get("/api/v1/can/coverage/history/total/count/summary")
    data = r.get_json()
    assert "total_runs" in data
    assert isinstance(data["total_runs"], int)
