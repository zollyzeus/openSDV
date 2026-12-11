"""Rounds 1481-1490: FIBEX ECU frames count, ARXML frame is-NM, NM repeat message time,
DBC message signals max, scripts runs queued count, LDF slaves names list,
SOME/IP client ID, gateway bidirectional count, ODX DTCs fault memory count, coverage error req count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1481: FIBEX ECU frames count condensed summary ─────────────────────

def test_can_fibex_ecu_frames_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1481/ecu/MyEcu/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1482: ARXML frame is-NM flag condensed summary ─────────────────────

def test_can_arxml_frame_is_nm_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1482/frame/MyFrame/is-nm/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1483: NM session repeat message time condensed summary ──────────────

def test_can_nm_repeat_message_time_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1483/repeat-message-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1484: DBC message signals max value condensed summary ───────────────

def test_can_dbc_message_signals_max_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1484/message/100/signals/max/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1485: Scripts runs queued count condensed summary ──────────────────

def test_can_scripts_runs_queued_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/queued/count/summary")
    assert r.status_code == 200


def test_can_scripts_runs_queued_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/queued/count/summary")
    data = r.get_json()
    assert "queued_count" in data
    assert "total" in data
    assert isinstance(data["queued_count"], int)


# ── Round 1486: LDF slaves names list condensed summary ──────────────────────

def test_can_lin_slaves_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1486/slaves/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1487: SOME/IP service client ID condensed summary ──────────────────

def test_can_someip_client_id_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1487/client-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1488: Gateway rules bidirectional count condensed summary ───────────

def test_can_gateway_rules_bidirectional_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/bidirectional/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_bidirectional_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/bidirectional/count/summary")
    data = r.get_json()
    assert "bidirectional_count" in data
    assert "total_rules" in data
    assert isinstance(data["bidirectional_count"], int)


# ── Round 1489: ODX DTCs fault memory count condensed summary ────────────────

def test_can_odx_dtcs_fault_memory_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1489/dtcs/fault-memory/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1490: Coverage latest requirements error count condensed summary ─────

def test_can_coverage_latest_requirements_error_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/error/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_error_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/error/count/summary")
    data = r.get_json()
    assert "error_count" in data
    assert "total" in data
    assert "run_id" in data
    assert isinstance(data["error_count"], int)
