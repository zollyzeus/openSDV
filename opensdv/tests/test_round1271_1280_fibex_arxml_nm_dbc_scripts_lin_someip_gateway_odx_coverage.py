"""Rounds 1271-1280: FIBEX ECU detail, ARXML frame signals list, NM timeout ms,
DBC FD count, scripts last error, LDF frame IDs, SOME/IP detail,
gateway dst channel, ODX DTC description, coverage history by-project."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1271: FIBEX ECU detail condensed summary ───────────────────────────

def test_can_fibex_ecu_detail_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1271/ecu/MyECU/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1272: ARXML frame signals list condensed summary ───────────────────

def test_can_arxml_frame_signals_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1272/frame/MyFrame/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1273: NM session timeout ms condensed summary ──────────────────────

def test_can_nm_timeout_ms_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1273/timeout/ms/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1274: DBC CAN-FD messages count condensed summary ──────────────────

def test_can_dbc_fd_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1274/messages/fd/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1275: Scripts last run error condensed summary ─────────────────────

def test_can_scripts_last_error_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/error/summary")
    assert r.status_code == 200


def test_can_scripts_last_error_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/error/summary")
    data = r.get_json()
    assert "error_msg" in data
    assert "run_id" in data


# ── Round 1276: LDF frame IDs list condensed summary ─────────────────────────

def test_can_lin_frames_ids_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1276/frames/ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1277: SOME/IP service detail condensed summary ─────────────────────

def test_can_someip_service_detail_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1277/service-detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1278: Gateway rule dst channel condensed summary ───────────────────

def test_can_gateway_dst_channel_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1278/dst/channel/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1279: ODX DTC description condensed summary ────────────────────────

def test_can_odx_dtc_description_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1279/dtc/P0001/description/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1280: Coverage history by-project count condensed summary ───────────

def test_can_coverage_history_by_project_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/count/by-project/summary")
    assert r.status_code == 200


def test_can_coverage_history_by_project_shape(client):
    r = client.get("/api/v1/can/coverage/history/count/by-project/summary")
    data = r.get_json()
    assert "by_project" in data
    assert "total" in data
    assert isinstance(data["by_project"], dict)
