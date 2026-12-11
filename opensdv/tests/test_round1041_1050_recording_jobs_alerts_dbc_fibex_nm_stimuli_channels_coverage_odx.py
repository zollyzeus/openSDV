"""Rounds 1041-1050: recording name, job created, alerts fired total,
DBC message name, FIBEX nodes count, NM cycle, stimuli loop,
channels all stats, coverage latest id, ODX name."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1041: Recording session name condensed summary ─────────────────────

def test_can_recording_name_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1041/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1042: Job creation timestamp condensed summary ─────────────────────

def test_can_job_created_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1042/created/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1043: Alerts total fired count condensed summary ───────────────────

def test_can_alerts_fired_total_returns_200(client):
    r = client.get("/api/v1/can/alerts/fired/total/count/summary")
    assert r.status_code == 200


def test_can_alerts_fired_total_shape(client):
    r = client.get("/api/v1/can/alerts/fired/total/count/summary")
    data = r.get_json()
    assert "total_fired" in data
    assert "currently_active" in data
    assert isinstance(data["total_fired"], int)
    assert isinstance(data["currently_active"], int)


# ── Round 1044: DBC message name condensed summary ───────────────────────────

def test_can_dbc_message_name_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1044/message/1/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1045: FIBEX nodes count condensed summary ──────────────────────────

def test_can_fibex_nodes_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1045/nodes/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1046: NM session cycle condensed summary ───────────────────────────

def test_can_nm_cycle_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1046/cycle/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1047: Stimulus loop status condensed summary ───────────────────────

def test_can_stimuli_loop_unknown(client):
    r = client.get("/api/v1/can/stimuli/no_such_1047/loop/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1048: All channels aggregate stats condensed summary ───────────────

def test_can_channels_all_stats_returns_200(client):
    r = client.get("/api/v1/can/channels/all/stats/summary")
    assert r.status_code == 200


def test_can_channels_all_stats_shape(client):
    r = client.get("/api/v1/can/channels/all/stats/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "total_frames" in data
    assert isinstance(data["channel_count"], int)
    assert isinstance(data["total_frames"], int)


# ── Round 1049: Coverage latest report ID condensed summary ──────────────────

def test_can_coverage_latest_id_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/id/summary")
    assert r.status_code == 200


def test_can_coverage_latest_id_shape(client):
    r = client.get("/api/v1/can/coverage/latest/id/summary")
    data = r.get_json()
    assert "run_id" in data
    assert "timestamp" in data


# ── Round 1050: ODX database name condensed summary ──────────────────────────

def test_can_odx_name_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1050/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
