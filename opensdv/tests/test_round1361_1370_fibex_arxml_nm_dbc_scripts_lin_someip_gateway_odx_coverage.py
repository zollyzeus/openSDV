"""Rounds 1361-1370: FIBEX ECU frames detail, ARXML frame big-endian count, NM node NM-ID list,
DBC message signal count, scripts last output, LDF frame signal names, SOME/IP all running count,
gateway rules total IDs count, ODX DTC detail list, coverage latest pass rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1361: FIBEX ECU frames detail condensed summary ────────────────────

def test_can_fibex_ecu_frames_detail_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1361/ecu/MyEcu/frames/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1362: ARXML frame big-endian signal count condensed summary ─────────

def test_can_arxml_frame_big_endian_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1362/frame/MyFrame/big-endian/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1363: NM session node NM-ID list condensed summary ─────────────────

def test_can_nm_nodes_nm_id_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1363/nodes/nm-id/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1364: DBC message signal count condensed summary ───────────────────

def test_can_dbc_message_signal_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1364/message/100/signal/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1365: Scripts last run output condensed summary ────────────────────

def test_can_scripts_runs_output_last_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/output/last/summary")
    assert r.status_code == 200


def test_can_scripts_runs_output_last_shape(client):
    r = client.get("/api/v1/can/scripts/runs/output/last/summary")
    data = r.get_json()
    assert "output" in data
    assert "run_id" in data
    assert "script_id" in data


# ── Round 1366: LDF frame signal names condensed summary ─────────────────────

def test_can_lin_frame_signal_names_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1366/frame/MyFrame/signal/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1367: SOME/IP all running count condensed summary ──────────────────

def test_can_someip_all_running_count_returns_200(client):
    r = client.get("/api/v1/can/someip/all/running/count/summary")
    assert r.status_code == 200


def test_can_someip_all_running_count_shape(client):
    r = client.get("/api/v1/can/someip/all/running/count/summary")
    data = r.get_json()
    assert "running_count" in data
    assert "total" in data
    assert isinstance(data["running_count"], int)


# ── Round 1368: Gateway rules total IDs count condensed summary ───────────────

def test_can_gateway_rules_ids_total_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/ids/total/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_ids_total_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/ids/total/count/summary")
    data = r.get_json()
    assert "total_id_count" in data
    assert "rule_count" in data
    assert isinstance(data["total_id_count"], int)


# ── Round 1369: ODX DTC detail list condensed summary ────────────────────────

def test_can_odx_dtcs_detail_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1369/dtcs/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1370: Coverage latest pass rate condensed summary ──────────────────

def test_can_coverage_latest_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/pass/rate/summary")
    assert r.status_code == 200


def test_can_coverage_latest_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/latest/pass/rate/summary")
    data = r.get_json()
    assert "pass_rate" in data
    assert "run_id" in data
    assert "total" in data
