"""Rounds 1311-1320: FIBEX extended frames count, ARXML frame signal names, NM nodes total count,
DBC min DLC, scripts active count, LDF signal subscribers list, SOME/IP events detail,
gateway src unique count, ODX ecu-mems count, coverage latest summary detail."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1311: FIBEX extended frames count condensed summary ────────────────

def test_can_fibex_frames_extended_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1311/frames/extended/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1312: ARXML frame signal names condensed summary ───────────────────

def test_can_arxml_frame_signals_names_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1312/frame/MyFrame/signals/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1313: NM session total node count condensed summary ────────────────

def test_can_nm_nodes_total_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1313/nodes/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1314: DBC messages minimum DLC condensed summary ───────────────────

def test_can_dbc_messages_dlc_min_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1314/messages/dlc/min/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1315: Active scripts count condensed summary ───────────────────────

def test_can_scripts_active_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/active/count/summary")
    assert r.status_code == 200


def test_can_scripts_active_count_shape(client):
    r = client.get("/api/v1/can/scripts/active/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "total_runs" in data
    assert isinstance(data["active_count"], int)


# ── Round 1316: LDF signal subscribers list condensed summary ────────────────

def test_can_lin_signal_subscribers_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1316/signal/MySig/subscribers/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1317: SOME/IP events detail condensed summary ──────────────────────

def test_can_someip_events_detail_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1317/events/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1318: Gateway rules unique source count condensed summary ───────────

def test_can_gateway_rules_src_unique_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/src/unique/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_src_unique_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/src/unique/count/summary")
    data = r.get_json()
    assert "unique_src_count" in data
    assert "total_rules" in data
    assert isinstance(data["unique_src_count"], int)


# ── Round 1319: ODX ecu-mems count condensed summary ─────────────────────────

def test_can_odx_ecu_mems_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1319/ecu-mems/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1320: Coverage latest summary detail condensed summary ──────────────

def test_can_coverage_latest_summary_detail_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/summary/detail/summary")
    assert r.status_code == 200


def test_can_coverage_latest_summary_detail_shape(client):
    r = client.get("/api/v1/can/coverage/latest/summary/detail/summary")
    data = r.get_json()
    assert "summary" in data
    assert "run_id" in data
    assert "project" in data
