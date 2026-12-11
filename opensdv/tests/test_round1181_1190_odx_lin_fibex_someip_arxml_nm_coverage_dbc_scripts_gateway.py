"""Rounds 1181-1190: ODX DOPs count, LDF frame publisher, FIBEX ECU channel count,
SOME/IP instance host, ARXML frame signal count, NM started flag,
coverage unknown list, DBC message names, scripts failed count, gateway rule enabled."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1181: ODX DOPs count condensed summary ─────────────────────────────

def test_can_odx_dops_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1181/dops/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1182: LDF frame publisher condensed summary ────────────────────────

def test_can_lin_frame_publisher_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1182/frame/MyFrame/publisher/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1183: FIBEX ECU channel count condensed summary ────────────────────

def test_can_fibex_ecu_channels_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1183/ecu/MyECU/channels/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1184: SOME/IP instance host condensed summary ──────────────────────

def test_can_someip_instance_host_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1184/instance/host/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1185: ARXML frame signals count condensed summary ──────────────────

def test_can_arxml_frame_signals_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1185/frame/MyFrame/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1186: NM session started flag condensed summary ────────────────────

def test_can_nm_started_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1186/started/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1187: Coverage unknown list condensed summary ──────────────────────

def test_can_coverage_unknown_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/unknown/list/summary")
    assert r.status_code == 200


def test_can_coverage_unknown_list_shape(client):
    r = client.get("/api/v1/can/coverage/latest/unknown/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "unknown" in data
    assert "run_id" in data
    assert isinstance(data["unknown"], list)


# ── Round 1188: DBC message names list condensed summary ─────────────────────

def test_can_dbc_messages_names_list_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1188/messages/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1189: Scripts failed runs count condensed summary ──────────────────

def test_can_scripts_failed_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/failed/count/summary")
    assert r.status_code == 200


def test_can_scripts_failed_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/failed/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "total" in data
    assert isinstance(data["failed_count"], int)


# ── Round 1190: Gateway rule enabled flag condensed summary ──────────────────

def test_can_gateway_rule_enabled_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1190/enabled/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
