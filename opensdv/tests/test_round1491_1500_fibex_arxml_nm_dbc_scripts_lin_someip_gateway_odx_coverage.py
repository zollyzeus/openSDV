"""Rounds 1491-1500: FIBEX channel frames count, ARXML signals all count, NM timeout time,
DBC message signals min, scripts last run script name, LDF schedules total count,
SOME/IP server ID, gateway rules with-map count, ODX services with response count, coverage run start time."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1491: FIBEX channel frames count condensed summary ─────────────────

def test_can_fibex_channel_frames_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1491/channel/MyChan/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1492: ARXML signals all count condensed summary ────────────────────

def test_can_arxml_signals_all_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1492/signals/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1493: NM session timeout time condensed summary ────────────────────

def test_can_nm_timeout_time_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1493/timeout-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1494: DBC message signals min value condensed summary ───────────────

def test_can_dbc_message_signals_min_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1494/message/100/signals/min/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1495: Scripts last run script name condensed summary ────────────────

def test_can_scripts_runs_last_script_name_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/script-name/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_script_name_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/script-name/summary")
    data = r.get_json()
    assert "script_name" in data
    assert "run_id" in data


# ── Round 1496: LDF schedules total count condensed summary ──────────────────

def test_can_lin_schedules_total_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1496/schedules/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1497: SOME/IP service server ID condensed summary ──────────────────

def test_can_someip_server_id_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1497/server-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1498: Gateway rules with-map count condensed summary ───────────────

def test_can_gateway_rules_with_map_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-map/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_map_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-map/count/summary")
    data = r.get_json()
    assert "with_map_count" in data
    assert "total_rules" in data
    assert isinstance(data["with_map_count"], int)


# ── Round 1499: ODX services with response count condensed summary ────────────

def test_can_odx_services_with_response_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1499/services/with-response/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1500: Coverage latest run start time condensed summary ──────────────

def test_can_coverage_latest_run_start_time_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/start-time/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_start_time_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/start-time/summary")
    data = r.get_json()
    assert "started_at" in data
    assert "run_id" in data
