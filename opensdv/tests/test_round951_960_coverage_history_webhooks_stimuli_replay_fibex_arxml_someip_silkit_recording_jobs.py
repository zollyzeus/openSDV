"""Rounds 951-960: Coverage history count, all-webhooks deliveries count,
stimulus steps count, replay frames remaining, FIBEX channels count,
ARXML ECUs count, SOME/IP services count, SIL Kit participants count,
recent recording sessions list, pending jobs count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 951: Coverage history count condensed summary ──────────────────────

def test_coverage_history_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/count/summary")
    assert r.status_code == 200


def test_coverage_history_count_shape(client):
    r = client.get("/api/v1/can/coverage/history/count/summary")
    data = r.get_json()
    assert "history_count" in data
    assert isinstance(data["history_count"], int)
    assert data["history_count"] >= 0


# ── Round 952: All webhooks deliveries count condensed summary ───────────────

def test_webhooks_all_deliveries_count_returns_200(client):
    r = client.get("/api/v1/can/webhooks/all/deliveries/count/summary")
    assert r.status_code == 200


def test_webhooks_all_deliveries_count_shape(client):
    r = client.get("/api/v1/can/webhooks/all/deliveries/count/summary")
    data = r.get_json()
    assert "webhook_count" in data
    assert "total_deliveries" in data
    assert isinstance(data["webhook_count"], int)
    assert isinstance(data["total_deliveries"], int)


# ── Round 953: Stimulus job steps count condensed summary ────────────────────

def test_stimulus_steps_count_unknown(client):
    r = client.get("/api/v1/can/stimuli/no_such_953/steps/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 954: Replay session frames remaining condensed summary ──────────────

def test_replay_frames_remaining_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_954/frames/remaining/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 955: FIBEX channels count condensed summary ────────────────────────

def test_can_fibex_channels_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_955/channels/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 956: ARXML ECUs count condensed summary ────────────────────────────

def test_can_arxml_ecus_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_956/ecus/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 957: SOME/IP services count condensed summary ──────────────────────

def test_can_someip_services_count_returns_200(client):
    r = client.get("/api/v1/can/someip/services/count/summary")
    assert r.status_code == 200


def test_can_someip_services_count_shape(client):
    r = client.get("/api/v1/can/someip/services/count/summary")
    data = r.get_json()
    assert "service_count" in data
    assert isinstance(data["service_count"], int)
    assert data["service_count"] >= 0


# ── Round 958: SIL Kit participants count condensed summary ──────────────────

def test_can_silkit_participants_count_returns_200(client):
    r = client.get("/api/v1/can/silkit/participants/count/summary")
    assert r.status_code == 200


def test_can_silkit_participants_count_shape(client):
    r = client.get("/api/v1/can/silkit/participants/count/summary")
    data = r.get_json()
    assert "participant_count" in data
    assert isinstance(data["participant_count"], int)
    assert data["participant_count"] >= 0


# ── Round 959: Recent recording sessions list condensed summary ───────────────

def test_recording_sessions_recent_list_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/recent/list/summary")
    assert r.status_code == 200


def test_recording_sessions_recent_list_shape(client):
    r = client.get("/api/v1/can/recording/sessions/recent/list/summary")
    data = r.get_json()
    assert "total_count" in data
    assert "recent_count" in data
    assert "session_ids" in data
    assert isinstance(data["total_count"], int)
    assert isinstance(data["recent_count"], int)
    assert isinstance(data["session_ids"], list)


# ── Round 960: Pending jobs count condensed summary ──────────────────────────

def test_can_jobs_pending_count_returns_200(client):
    r = client.get("/api/v1/can/jobs/pending/count/summary")
    assert r.status_code == 200


def test_can_jobs_pending_count_shape(client):
    r = client.get("/api/v1/can/jobs/pending/count/summary")
    data = r.get_json()
    assert "pending_count" in data
    assert isinstance(data["pending_count"], int)
    assert data["pending_count"] >= 0
