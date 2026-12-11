"""Rounds 1551-1560: FIBEX channel protocol, ARXML signal byte order, NM nodes all count,
DBC message signals all names list, scripts last run duration, LDF frame signals total count,
SOME/IP methods all count, gateway rules enabled total count, ODX DTCs all count, coverage failed req total count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1551: FIBEX channel protocol condensed summary ─────────────────────

def test_can_fibex_channel_protocol_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1551/channel/MyChan/protocol/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1552: ARXML signal byte order condensed summary ────────────────────

def test_can_arxml_signal_byte_order_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1552/signal/MySig/byte-order/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1553: NM session nodes all count condensed summary ─────────────────

def test_can_nm_nodes_all_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1553/nodes/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1554: DBC message signals all names list condensed summary ──────────

def test_can_dbc_message_signals_all_names_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1554/message/100/signals/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1555: Scripts last run duration condensed summary ──────────────────

def test_can_scripts_runs_last_run_duration_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/run-duration/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_run_duration_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/run-duration/summary")
    data = r.get_json()
    assert "duration" in data
    assert "run_id" in data


# ── Round 1556: LDF frame signals total count condensed summary ───────────────

def test_can_lin_frame_signals_total_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1556/frame/MyFrame/signals/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1557: SOME/IP methods all count condensed summary ──────────────────

def test_can_someip_methods_all_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1557/methods/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1558: Gateway rules enabled total count condensed summary ───────────

def test_can_gateway_rules_enabled_total_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/total/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_enabled_total_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/total/count/summary")
    data = r.get_json()
    assert "enabled_count" in data
    assert "total" in data
    assert isinstance(data["enabled_count"], int)


# ── Round 1559: ODX DTCs all count condensed summary ─────────────────────────

def test_can_odx_dtcs_all_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1559/dtcs/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1560: Coverage latest requirements failed total count condensed summary

def test_can_coverage_latest_requirements_failed_total_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/failed/total/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_failed_total_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/failed/total/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "total" in data
    assert "run_id" in data
