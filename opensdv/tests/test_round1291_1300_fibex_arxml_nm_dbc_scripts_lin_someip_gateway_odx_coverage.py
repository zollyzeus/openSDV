"""Rounds 1291-1300: FIBEX frame is-FD, ARXML cluster channels, NM session detail,
DBC sender count, scripts by-script count, LDF frame signals count, SOME/IP version,
gateway rule detail, ODX service semantic, coverage latest run detail."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1291: FIBEX frame is-FD flag condensed summary ─────────────────────

def test_can_fibex_frame_is_fd_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1291/frame/MyFrame/is-fd/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1292: ARXML cluster channels condensed summary ─────────────────────

def test_can_arxml_cluster_channels_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1292/cluster/CAN1/channels/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1293: NM session detail condensed summary ──────────────────────────

def test_can_nm_session_detail_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1293/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1294: DBC unique sender count condensed summary ────────────────────

def test_can_dbc_sender_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1294/messages/sender/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1295: Scripts run count by-script condensed summary ────────────────

def test_can_scripts_count_by_script_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/count/by-script/summary")
    assert r.status_code == 200


def test_can_scripts_count_by_script_shape(client):
    r = client.get("/api/v1/can/scripts/runs/count/by-script/summary")
    data = r.get_json()
    assert "by_script" in data
    assert "total" in data
    assert isinstance(data["by_script"], dict)


# ── Round 1296: LDF frame signal slot count condensed summary ────────────────

def test_can_lin_frame_signals_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1296/frame/MyFrame/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1297: SOME/IP version condensed summary ────────────────────────────

def test_can_someip_version_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1297/version/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1298: Gateway rule detail condensed summary ────────────────────────

def test_can_gateway_rule_detail_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1298/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1299: ODX service semantic condensed summary ───────────────────────

def test_can_odx_service_semantic_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1299/service/MySvc/semantic/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1300: Coverage latest run detail condensed summary ──────────────────

def test_can_coverage_latest_run_detail_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/detail/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_detail_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/detail/summary")
    data = r.get_json()
    assert "run_id" in data
    assert "project" in data
    assert "total" in data
    assert "passed" in data
    assert "failed" in data
    assert "unknown" in data
