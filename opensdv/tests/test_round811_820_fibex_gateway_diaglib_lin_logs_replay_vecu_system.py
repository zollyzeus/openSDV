"""Rounds 811-820: FIBEX lin-frames/flexray count, gateway status, diaglib info,
LDF schedules count, logs count, replay job/count, vecu by-platform count, system summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 811: FIBEX LIN frames count condensed summary ──────────────────────

def test_fibex_lin_frames_count_unknown(client):
    r = client.get("/api/v1/fibex/no_such_811/lin-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 812: FIBEX FlexRay clusters count condensed summary ────────────────

def test_fibex_flexray_clusters_count_unknown(client):
    r = client.get("/api/v1/fibex/no_such_812/flexray-clusters/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 813: CAN gateway status condensed summary ──────────────────────────

def test_gateway_status_returns_200(client):
    r = client.get("/api/v1/can/gateway/status/summary")
    assert r.status_code == 200


def test_gateway_status_shape(client):
    r = client.get("/api/v1/can/gateway/status/summary")
    data = r.get_json()
    assert "running" in data
    assert "active_rules" in data
    assert "total_rules" in data
    assert isinstance(data["total_rules"], int)


# ── Round 814: DiagLib suite info condensed summary ──────────────────────────

def test_diaglib_suite_info_unknown(client):
    r = client.get("/api/v1/diaglib/no_such_814/info/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 815: LDF schedules count condensed summary ─────────────────────────

def test_ldf_schedules_count_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_815/schedules/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 816: Log entries count condensed summary ───────────────────────────

def test_logs_count_returns_200(client):
    r = client.get("/api/v1/logs/count/summary")
    assert r.status_code == 200


def test_logs_count_shape(client):
    r = client.get("/api/v1/logs/count/summary")
    data = r.get_json()
    assert "log_count" in data
    assert isinstance(data["log_count"], int)
    assert data["log_count"] >= 0


# ── Round 817: Legacy replay job condensed summary ───────────────────────────

def test_replay_job_summary_unknown(client):
    r = client.get("/api/v1/replay/no_such_817/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 818: Legacy replays count condensed summary ────────────────────────

def test_replay_count_returns_200(client):
    r = client.get("/api/v1/replay/count/summary")
    assert r.status_code == 200


def test_replay_count_shape(client):
    r = client.get("/api/v1/replay/count/summary")
    data = r.get_json()
    assert "replay_count" in data
    assert isinstance(data["replay_count"], int)
    assert data["replay_count"] >= 0


# ── Round 819: vECU by-platform count condensed summary ──────────────────────

def test_vecu_by_platform_count_returns_200(client):
    r = client.get("/api/v1/vecu/by-platform/mcu/count/summary")
    assert r.status_code == 200


def test_vecu_by_platform_count_shape(client):
    r = client.get("/api/v1/vecu/by-platform/mpu/count/summary")
    data = r.get_json()
    assert "platform" in data
    assert "vecu_count" in data
    assert isinstance(data["vecu_count"], int)


# ── Round 820: System condensed summary ──────────────────────────────────────

def test_system_summary_returns_200(client):
    r = client.get("/api/v1/system/summary")
    assert r.status_code == 200


def test_system_summary_shape(client):
    r = client.get("/api/v1/system/summary")
    data = r.get_json()
    assert "uptime_s" in data
    assert "signal_count" in data
    assert "node_count" in data
    assert "dbc_count" in data
    assert isinstance(data["uptime_s"], (int, float))
    assert data["uptime_s"] >= 0
