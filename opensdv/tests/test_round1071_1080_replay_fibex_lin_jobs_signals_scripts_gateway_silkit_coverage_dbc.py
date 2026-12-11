"""Rounds 1071-1080: replay total count, FIBEX LIN count, LDF master,
jobs failed, signal sample count, scripts runs, gateway enabled,
SIL Kit bridge running, coverage history project, DBC filter list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1071: Replay sessions total count condensed summary ─────────────────

def test_can_replay_total_count_returns_200(client):
    r = client.get("/api/v1/can/replay/total/count/summary")
    assert r.status_code == 200


def test_can_replay_total_count_shape(client):
    r = client.get("/api/v1/can/replay/total/count/summary")
    data = r.get_json()
    assert "total" in data
    assert isinstance(data["total"], int)


# ── Round 1072: FIBEX LIN frames count condensed summary ─────────────────────

def test_can_fibex_lin_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1072/lin/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1073: LDF master node condensed summary ────────────────────────────

def test_can_lin_ldf_master_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1073/master/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1074: Jobs failed count condensed summary ──────────────────────────

def test_can_jobs_failed_count_returns_200(client):
    r = client.get("/api/v1/can/jobs/failed/count/summary")
    assert r.status_code == 200


def test_can_jobs_failed_count_shape(client):
    r = client.get("/api/v1/can/jobs/failed/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "total" in data
    assert isinstance(data["failed_count"], int)


# ── Round 1075: Signal sample count condensed summary ────────────────────────

def test_can_signal_sample_count_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_1075/sample/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1076: Scripts runs total count condensed summary ───────────────────

def test_can_scripts_runs_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/count/summary")
    assert r.status_code == 200


def test_can_scripts_runs_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/count/summary")
    data = r.get_json()
    assert "run_count" in data
    assert isinstance(data["run_count"], int)


# ── Round 1077: Gateway enabled rules count condensed summary ────────────────

def test_can_gateway_enabled_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/enabled/count/summary")
    assert r.status_code == 200


def test_can_gateway_enabled_count_shape(client):
    r = client.get("/api/v1/can/gateway/enabled/count/summary")
    data = r.get_json()
    assert "enabled_count" in data
    assert "total_count" in data
    assert isinstance(data["enabled_count"], int)


# ── Round 1078: SIL Kit bridge running status condensed summary ──────────────

def test_can_silkit_bridge_running_unknown(client):
    r = client.get("/api/v1/can/silkit/no_such_1078/running/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1079: Coverage history latest project condensed summary ─────────────

def test_can_coverage_history_latest_project_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/latest/project/summary")
    assert r.status_code == 200


def test_can_coverage_history_latest_project_shape(client):
    r = client.get("/api/v1/can/coverage/history/latest/project/summary")
    data = r.get_json()
    assert "project" in data
    assert "timestamp" in data


# ── Round 1080: DBC filter IDs list condensed summary ────────────────────────

def test_can_dbc_filter_list_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1080/filter/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
