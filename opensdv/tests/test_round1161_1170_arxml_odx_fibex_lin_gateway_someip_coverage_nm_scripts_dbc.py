"""Rounds 1161-1170: ARXML signal detail, ODX ECU-mem count, FIBEX frame signals,
LDF frame detail, gateway dst list, SOME/IP multicast, coverage summary project,
NM running count, scripts timeout, DBC message signal names."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1161: ARXML signal detail condensed summary ────────────────────────

def test_can_arxml_signal_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1161/signal/MySig/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1162: ODX ECU-mem count condensed summary ──────────────────────────

def test_can_odx_ecu_mem_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1162/ecu-mem/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1163: FIBEX frame signals count condensed summary ──────────────────

def test_can_fibex_frame_signals_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1163/frame/MyFrame/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1164: LDF frame detail condensed summary ───────────────────────────

def test_can_lin_frame_detail_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1164/frame/MyFrame/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1165: Gateway dst list condensed summary ───────────────────────────

def test_can_gateway_dst_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/dst/list/summary")
    assert r.status_code == 200


def test_can_gateway_dst_list_shape(client):
    r = client.get("/api/v1/can/gateway/dst/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "dsts" in data
    assert isinstance(data["dsts"], list)


# ── Round 1166: SOME/IP multicast condensed summary ──────────────────────────

def test_can_someip_multicast_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1166/multicast/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1167: Coverage summary project condensed summary ───────────────────

def test_can_coverage_summary_project_returns_200(client):
    r = client.get("/api/v1/can/coverage/summary/project/summary")
    assert r.status_code == 200


def test_can_coverage_summary_project_shape(client):
    r = client.get("/api/v1/can/coverage/summary/project/summary")
    data = r.get_json()
    assert "project" in data
    assert "run_id" in data


# ── Round 1168: NM sessions running count condensed summary ──────────────────

def test_can_nm_sessions_running_count_returns_200(client):
    r = client.get("/api/v1/can/nm/sessions/running/count/summary")
    assert r.status_code == 200


def test_can_nm_sessions_running_count_shape(client):
    r = client.get("/api/v1/can/nm/sessions/running/count/summary")
    data = r.get_json()
    assert "running_count" in data
    assert isinstance(data["running_count"], int)


# ── Round 1169: Scripts timeout condensed summary ────────────────────────────

def test_can_scripts_timeout_returns_200(client):
    r = client.get("/api/v1/can/scripts/timeout/summary")
    assert r.status_code == 200


def test_can_scripts_timeout_shape(client):
    r = client.get("/api/v1/can/scripts/timeout/summary")
    data = r.get_json()
    assert "timeout_s" in data


# ── Round 1170: DBC message signal names condensed summary ───────────────────

def test_can_dbc_message_signals_names_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1170/message/100/signals/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
