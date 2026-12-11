"""Rounds 1381-1390: FIBEX LIN cluster names list, ARXML frames receiver list, NM is-started,
DBC messages max-DLC list, scripts last script-ID, LDF schedules names list, SOME/IP instance ID,
gateway transforms list, ODX tables names list, coverage history avg pass rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1381: FIBEX LIN cluster names list condensed summary ───────────────

def test_can_fibex_lin_clusters_names_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1381/lin-clusters/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1382: ARXML frames receiver list condensed summary ─────────────────

def test_can_arxml_frames_receiver_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1382/frames/receiver/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1383: NM session is-started flag condensed summary ─────────────────

def test_can_nm_is_started_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1383/is-started/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1384: DBC messages max-DLC list condensed summary ──────────────────

def test_can_dbc_messages_dlc_max_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1384/messages/dlc/max/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1385: Scripts last run script-ID condensed summary ─────────────────

def test_can_scripts_runs_last_script_id_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/script-id/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_script_id_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/script-id/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "run_id" in data


# ── Round 1386: LDF schedules names list condensed summary ───────────────────

def test_can_lin_schedules_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1386/schedules/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1387: SOME/IP instance ID condensed summary ────────────────────────

def test_can_someip_instance_id_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1387/instance-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1388: Gateway rules transforms list condensed summary ───────────────

def test_can_gateway_rules_transforms_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/transforms/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_transforms_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/transforms/list/summary")
    data = r.get_json()
    assert "transforms" in data
    assert "count" in data
    assert isinstance(data["transforms"], list)


# ── Round 1389: ODX tables names list condensed summary ──────────────────────

def test_can_odx_tables_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1389/tables/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1390: Coverage history average pass rate condensed summary ───────────

def test_can_coverage_history_pass_rate_avg_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/pass-rate/avg/summary")
    assert r.status_code == 200


def test_can_coverage_history_pass_rate_avg_shape(client):
    r = client.get("/api/v1/can/coverage/history/pass-rate/avg/summary")
    data = r.get_json()
    assert "avg_pass_rate" in data
    assert "history_count" in data
