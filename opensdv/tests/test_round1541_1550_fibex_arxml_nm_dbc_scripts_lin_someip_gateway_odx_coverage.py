"""Rounds 1541-1550: FIBEX channel speed, ARXML signal start bit, NM message cycle time,
DBC message senders count, scripts last run script output, LDF signal encoding,
SOME/IP SD request time, gateway map all keys list, ODX comparams total count, coverage run pass rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1541: FIBEX channel speed condensed summary ────────────────────────

def test_can_fibex_channel_speed_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1541/channel/MyChan/speed/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1542: ARXML signal start bit condensed summary ─────────────────────

def test_can_arxml_signal_start_bit_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1542/signal/MySig/start-bit/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1543: NM session message cycle time condensed summary ───────────────

def test_can_nm_message_cycle_time_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1543/message-cycle-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1544: DBC message senders count condensed summary ──────────────────

def test_can_dbc_message_senders_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1544/message/100/senders/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1545: Scripts last run script output condensed summary ──────────────

def test_can_scripts_runs_last_script_output_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/script-output/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_script_output_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/script-output/summary")
    data = r.get_json()
    assert "script_output" in data
    assert "run_id" in data


# ── Round 1546: LDF signal encoding condensed summary ────────────────────────

def test_can_lin_signal_encoding_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1546/signal/MySig/encoding/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1547: SOME/IP SD request time condensed summary ────────────────────

def test_can_someip_sd_request_time_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1547/sd/request-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1548: Gateway rules map all keys list condensed summary ─────────────

def test_can_gateway_rules_map_all_keys_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/map/all/keys/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_map_all_keys_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/map/all/keys/list/summary")
    data = r.get_json()
    assert "map_keys" in data
    assert "total" in data
    assert isinstance(data["map_keys"], list)


# ── Round 1549: ODX comparams total count condensed summary ──────────────────

def test_can_odx_comparams_total_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1549/comparams/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1550: Coverage latest run pass rate condensed summary ───────────────

def test_can_coverage_latest_run_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/pass-rate/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/pass-rate/summary")
    data = r.get_json()
    assert "pass_rate" in data
    assert "run_id" in data
