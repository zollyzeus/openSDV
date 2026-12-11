"""Rounds 1011-1020: Replay frames-sent count, job result, NM session state,
recording session tags, channel FPS, ODX params list, FIBEX gateway count,
ARXML receiver count, signals history total, coverage trend."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1011: Replay frames-sent count condensed summary ───────────────────

def test_can_replay_frames_sent_count_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_1011/frames-sent/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1012: Job result condensed summary ─────────────────────────────────

def test_can_job_result_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1012/result/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1013: NM session state condensed summary ───────────────────────────

def test_can_nm_session_state_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1013/state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1014: Recording session tags condensed summary ─────────────────────

def test_can_recording_session_tags_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1014/tags/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1015: Channel FPS condensed summary ────────────────────────────────

def test_can_channel_fps_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_1015/fps/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1016: ODX params list condensed summary ────────────────────────────

def test_can_odx_params_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1016/params/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1017: FIBEX gateway count condensed summary ────────────────────────

def test_can_fibex_gateway_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1017/gateway/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1018: ARXML receiver count condensed summary ───────────────────────

def test_can_arxml_receiver_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1018/receiver/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1019: Signals total history samples count condensed summary ─────────

def test_can_signals_history_total_count_returns_200(client):
    r = client.get("/api/v1/can/signals/history/total/count/summary")
    assert r.status_code == 200


def test_can_signals_history_total_count_shape(client):
    r = client.get("/api/v1/can/signals/history/total/count/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert "total_samples" in data
    assert isinstance(data["signal_count"], int)
    assert isinstance(data["total_samples"], int)


# ── Round 1020: Coverage trend condensed summary ─────────────────────────────

def test_can_coverage_trend_returns_200(client):
    r = client.get("/api/v1/can/coverage/trend/summary")
    assert r.status_code == 200


def test_can_coverage_trend_shape(client):
    r = client.get("/api/v1/can/coverage/trend/summary")
    data = r.get_json()
    assert "history_count" in data
    assert "trend" in data
    assert isinstance(data["history_count"], int)
    assert isinstance(data["trend"], list)
