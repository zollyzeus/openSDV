"""Rounds 1371-1380: FIBEX frames names list, ARXML frame first sender, NM sessions total count,
DBC message signal names list, script total run count, LDF frame ID, SOME/IP SD port detail,
gateway map keys list, ODX DOP names list, coverage history timestamps list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1371: FIBEX frames names list condensed summary ────────────────────

def test_can_fibex_frames_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1371/frames/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1372: ARXML frame first sender condensed summary ───────────────────

def test_can_arxml_frame_sender_first_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1372/frame/MyFrame/sender/first/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1373: NM sessions total count condensed summary ────────────────────

def test_can_nm_sessions_total_count_returns_200(client):
    r = client.get("/api/v1/can/nm/sessions/total/count/summary")
    assert r.status_code == 200


def test_can_nm_sessions_total_count_shape(client):
    r = client.get("/api/v1/can/nm/sessions/total/count/summary")
    data = r.get_json()
    assert "total_count" in data
    assert isinstance(data["total_count"], int)


# ── Round 1374: DBC message signal names list condensed summary ───────────────

def test_can_dbc_message_signals_names_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1374/message/100/signals/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1375: Script total run count condensed summary ─────────────────────

def test_can_scripts_script_total_runs_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/my_script_1375/total/runs/count/summary")
    assert r.status_code == 200


def test_can_scripts_script_total_runs_count_shape(client):
    r = client.get("/api/v1/can/scripts/my_script_1375/total/runs/count/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "run_count" in data
    assert isinstance(data["run_count"], int)


# ── Round 1376: LDF frame ID condensed summary ───────────────────────────────

def test_can_lin_frame_id_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1376/frame/MyFrame/id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1377: SOME/IP SD port detail condensed summary ─────────────────────

def test_can_someip_sd_port_detail_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1377/sd-port/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1378: Gateway rule map keys list condensed summary ──────────────────

def test_can_gateway_rules_map_keys_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/map/keys/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_map_keys_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/map/keys/list/summary")
    data = r.get_json()
    assert "map_keys" in data
    assert "total" in data
    assert isinstance(data["map_keys"], list)


# ── Round 1379: ODX DOP names list condensed summary ─────────────────────────

def test_can_odx_dops_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1379/dops/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1380: Coverage history timestamps list condensed summary ────────────

def test_can_coverage_history_timestamps_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/timestamps/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_timestamps_shape(client):
    r = client.get("/api/v1/can/coverage/history/timestamps/list/summary")
    data = r.get_json()
    assert "timestamps" in data
    assert "count" in data
    assert isinstance(data["timestamps"], list)
