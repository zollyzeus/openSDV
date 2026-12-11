"""Rounds 941-950: Active signals count, recording session size, job duration,
SOME/IP methods count, ARXML signals count, FIBEX LIN frames/FlexRay clusters count,
LDF frames count, channel bus-load, coverage tests count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 941: Active signals count condensed summary ────────────────────────

def test_can_signals_active_count_returns_200(client):
    r = client.get("/api/v1/can/signals/active/count/summary")
    assert r.status_code == 200


def test_can_signals_active_count_shape(client):
    r = client.get("/api/v1/can/signals/active/count/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert "active_count" in data
    assert isinstance(data["signal_count"], int)
    assert isinstance(data["active_count"], int)


# ── Round 942: Recording session size condensed summary ──────────────────────

def test_recording_session_size_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_942/size/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 943: Job duration condensed summary (can-prefix) ────────────────────

def test_can_job_duration_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_943/duration/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 944: SOME/IP service methods count condensed summary (can-prefix) ───

def test_can_someip_service_methods_count_unknown(client):
    r = client.get("/api/v1/can/someip/services/no_such_944/methods/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 945: ARXML signals count condensed summary (can-prefix) ────────────

def test_can_arxml_signals_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_945/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 946: FIBEX LIN frames count condensed summary (can-prefix) ─────────

def test_can_fibex_lin_frames_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_946/lin-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 947: FIBEX FlexRay clusters count condensed summary (can-prefix) ────

def test_can_fibex_flexray_clusters_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_947/flexray-clusters/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 948: LDF frames count condensed summary (can-prefix) ───────────────

def test_can_lin_frames_count_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_948/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 949: Channel bus-load count condensed summary ──────────────────────

def test_channel_bus_load_count_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_949/bus-load/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 950: Coverage tests count condensed summary ────────────────────────

def test_coverage_tests_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/tests/count/summary")
    assert r.status_code == 200


def test_coverage_tests_count_shape(client):
    r = client.get("/api/v1/can/coverage/tests/count/summary")
    data = r.get_json()
    assert "test_count" in data
    assert isinstance(data["test_count"], int)
    assert data["test_count"] >= 0
