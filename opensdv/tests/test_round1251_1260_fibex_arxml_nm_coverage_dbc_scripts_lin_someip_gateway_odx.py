"""Rounds 1251-1260: FIBEX LIN cluster detail, ARXML CAN-ID count, NM sent count,
coverage history timestamp, DBC by-DLC count, scripts last run ID,
LDF signal size, SOME/IP event names, gateway src channel, ODX service request."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1251: FIBEX LIN cluster detail condensed summary ───────────────────

def test_can_fibex_lin_cluster_detail_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1251/lin-cluster/CAN1/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1252: ARXML frames with CAN-ID count condensed summary ─────────────

def test_can_arxml_frames_can_ids_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1252/frames/can-ids/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1253: NM session sent count condensed summary ──────────────────────

def test_can_nm_sent_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1253/sent/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1254: Coverage history latest timestamp condensed summary ───────────

def test_can_coverage_history_timestamp_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/latest/timestamp/summary")
    assert r.status_code == 200


def test_can_coverage_history_timestamp_shape(client):
    r = client.get("/api/v1/can/coverage/history/latest/timestamp/summary")
    data = r.get_json()
    assert "timestamp" in data
    assert "run_id" in data


# ── Round 1255: DBC messages count by DLC condensed summary ──────────────────

def test_can_dbc_messages_count_by_dlc_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1255/messages/count/by-dlc/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1256: Scripts last run ID condensed summary ────────────────────────

def test_can_scripts_runs_last_id_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/id/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_id_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/id/summary")
    data = r.get_json()
    assert "run_id" in data
    assert "script_id" in data


# ── Round 1257: LDF signal size condensed summary ────────────────────────────

def test_can_lin_signal_size_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1257/signal/MySig/size/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1258: SOME/IP event names list condensed summary ───────────────────

def test_can_someip_event_names_list_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1258/events/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1259: Gateway rule source channel condensed summary ────────────────

def test_can_gateway_src_channel_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1259/src/channel/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1260: ODX service request condensed summary ────────────────────────

def test_can_odx_service_request_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1260/service/MySvc/request/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
