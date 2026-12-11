"""Rounds 1031-1040: Signal mean, NM sent count, replay speed,
recording state, job error, FIBEX total frames, DBC senders,
coverage failed count, channel latency, stimuli all list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1031: Signal mean value condensed summary ──────────────────────────

def test_can_signal_mean_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_1031/mean/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1032: NM session sent count condensed summary ──────────────────────

def test_can_nm_session_sent_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1032/sent/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1033: Replay session speed condensed summary ───────────────────────

def test_can_replay_speed_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_1033/speed/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1034: Recording session state condensed summary ────────────────────

def test_can_recording_state_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1034/state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1035: Job error condensed summary ──────────────────────────────────

def test_can_job_error_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1035/error/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1036: FIBEX total frames count condensed summary ───────────────────

def test_can_fibex_frames_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1036/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1037: DBC senders condensed summary ────────────────────────────────

def test_can_dbc_sender_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1037/sender/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1038: Coverage failed requirements count condensed summary ──────────

def test_can_coverage_failed_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/failed/count/summary")
    assert r.status_code == 200


def test_can_coverage_failed_count_shape(client):
    r = client.get("/api/v1/can/coverage/failed/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "total_count" in data
    assert isinstance(data["failed_count"], int)
    assert isinstance(data["total_count"], int)


# ── Round 1039: Channel message latency condensed summary ────────────────────

def test_can_channel_latency_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_1039/latency/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1040: Stimuli all jobs list condensed summary ──────────────────────

def test_can_stimuli_all_list_returns_200(client):
    r = client.get("/api/v1/can/stimuli/all/list/summary")
    assert r.status_code == 200


def test_can_stimuli_all_list_shape(client):
    r = client.get("/api/v1/can/stimuli/all/list/summary")
    data = r.get_json()
    assert "job_count" in data
    assert "jobs" in data
    assert isinstance(data["job_count"], int)
    assert isinstance(data["jobs"], list)
