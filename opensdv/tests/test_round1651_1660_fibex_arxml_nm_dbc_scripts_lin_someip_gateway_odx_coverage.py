"""Rounds 1651-1660: FIBEX PDU signals count, ARXML signal min value, NM coordinator sleep ready,
DBC signal max value, scripts last run start time, LDF frame byte-length,
SOME/IP interface version, gateway rules priority list, ODX service category, coverage history runs status list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1651: FIBEX PDU signals count condensed summary ────────────────────

def test_can_fibex_pdu_signals_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1651/pdu/MyPDU/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1652: ARXML signal min value condensed summary ─────────────────────

def test_can_arxml_signal_min_value_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1652/signal/MySig/min-value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1653: NM session coordinator sleep ready condensed summary ──────────

def test_can_nm_coordinator_sleep_ready_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1653/coordinator-sleep-ready/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1654: DBC signal max value condensed summary ───────────────────────

def test_can_dbc_signal_max_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1654/signal/MySig/max-value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1655: Scripts last run start time condensed summary ────────────────

def test_can_scripts_script_last_run_start_time_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1655/last-run/start-time/summary")
    assert r.status_code == 200


def test_can_scripts_script_last_run_start_time_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1655/last-run/start-time/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "start_time" in data
    assert "run_id" in data


# ── Round 1656: LDF frame byte-length condensed summary ──────────────────────

def test_can_lin_frame_byte_length_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1656/frame/MyFrame/byte-length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1657: SOME/IP interface version condensed summary ──────────────────

def test_can_someip_interface_version_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1657/interface-version/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1658: Gateway rules priority list condensed summary ────────────────

def test_can_gateway_rules_priority_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/priority/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_priority_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/priority/list/summary")
    data = r.get_json()
    assert "priorities" in data
    assert "count" in data
    assert isinstance(data["priorities"], list)


# ── Round 1659: ODX service category condensed summary ───────────────────────

def test_can_odx_service_category_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1659/service/MySvc/category/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1660: Coverage history runs status list condensed summary ───────────

def test_can_coverage_history_runs_status_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/status/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_runs_status_list_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/status/list/summary")
    data = r.get_json()
    assert "runs" in data
    assert "count" in data
    assert isinstance(data["runs"], list)
