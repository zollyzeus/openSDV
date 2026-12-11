"""Rounds 591-600: forced/stale signal counts, running/stopped node counts,
recording session channels count, channel frame count, gateway/routing enabled counts,
queued jobs count, signal group names summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_591", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp_591", "signals": ["RPM"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 591: Forced signals count condensed summary ────────────────────────

def test_signals_forced_count_returns_200(client):
    r = client.get("/api/v1/can/signals/forced/count/summary")
    assert r.status_code == 200


def test_signals_forced_count_shape(client):
    r = client.get("/api/v1/can/signals/forced/count/summary")
    data = r.get_json()
    assert "forced_count" in data
    assert isinstance(data["forced_count"], int)


def test_signals_forced_count_reflects_force(client):
    client.put("/api/v1/can/signals/FORCED_591/force", json={"value": 99.0})
    r = client.get("/api/v1/can/signals/forced/count/summary").get_json()
    assert r["forced_count"] >= 1


# ── Round 592: Stale signals count condensed summary ─────────────────────────

def test_signals_stale_count_returns_200(client):
    r = client.get("/api/v1/can/signals/stale/count/summary")
    assert r.status_code == 200


def test_signals_stale_count_shape(client):
    r = client.get("/api/v1/can/signals/stale/count/summary")
    data = r.get_json()
    assert "stale_count" in data
    assert isinstance(data["stale_count"], int)


# ── Round 593: Running nodes count condensed summary ─────────────────────────

def test_nodes_running_count_returns_200(client):
    r = client.get("/api/v1/can/nodes/running/count/summary")
    assert r.status_code == 200


def test_nodes_running_count_shape(client):
    r = client.get("/api/v1/can/nodes/running/count/summary")
    data = r.get_json()
    assert "running_count" in data
    assert isinstance(data["running_count"], int)


# ── Round 594: Stopped nodes count condensed summary ─────────────────────────

def test_nodes_stopped_count_returns_200(client):
    r = client.get("/api/v1/can/nodes/stopped/count/summary")
    assert r.status_code == 200


def test_nodes_stopped_count_shape(client):
    r = client.get("/api/v1/can/nodes/stopped/count/summary")
    data = r.get_json()
    assert "stopped_count" in data
    assert isinstance(data["stopped_count"], int)


def test_running_plus_stopped_equals_total(client):
    running = client.get("/api/v1/can/nodes/running/count/summary").get_json()["running_count"]
    stopped = client.get("/api/v1/can/nodes/stopped/count/summary").get_json()["stopped_count"]
    total = client.get("/api/v1/can/nodes/count/summary").get_json()["total"]
    assert running + stopped == total


# ── Round 595: Recording session channels count condensed summary ─────────────

def test_recording_session_channels_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_595/channels/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_channels_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/channels/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "channel_count" in data
    assert isinstance(data["channel_count"], int)


# ── Round 596: Channel trace frame count condensed summary ───────────────────

def test_channel_frames_count_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_596/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_frames_count_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/frames/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "frame_count" in data
    assert isinstance(data["frame_count"], int)


# ── Round 597: Gateway enabled rules count condensed summary ─────────────────

def test_gateway_enabled_summary_returns_200(client):
    r = client.get("/api/v1/can/gateway/enabled/summary")
    assert r.status_code == 200


def test_gateway_enabled_summary_shape(client):
    r = client.get("/api/v1/can/gateway/enabled/summary")
    data = r.get_json()
    assert "enabled_count" in data
    assert "total" in data
    assert isinstance(data["enabled_count"], int)


# ── Round 598: Routing enabled rules count condensed summary ─────────────────

def test_routing_enabled_summary_returns_200(client):
    r = client.get("/api/v1/can/routing/enabled/summary")
    assert r.status_code == 200


def test_routing_enabled_summary_shape(client):
    r = client.get("/api/v1/can/routing/enabled/summary")
    data = r.get_json()
    assert "enabled_count" in data
    assert "total" in data
    assert isinstance(data["enabled_count"], int)


# ── Round 599: Queued jobs count condensed summary ───────────────────────────

def test_jobs_pending_count_returns_200(client):
    r = client.get("/api/v1/jobs/pending/count/summary")
    assert r.status_code == 200


def test_jobs_pending_count_shape(client):
    r = client.get("/api/v1/jobs/pending/count/summary")
    data = r.get_json()
    assert "queued_count" in data
    assert isinstance(data["queued_count"], int)


# ── Round 600: Signal group names condensed summary ──────────────────────────

def test_signal_groups_names_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/groups/names/summary")
    assert r.status_code == 200


def test_signal_groups_names_summary_shape(client):
    r = client.get("/api/v1/can/signals/groups/names/summary")
    data = r.get_json()
    assert "group_count" in data
    assert "names" in data
    assert isinstance(data["names"], list)


def test_signal_groups_names_summary_reflects_group(client, group_id):
    r = client.get("/api/v1/can/signals/groups/names/summary").get_json()
    assert r["group_count"] >= 1
    assert "grp_591" in r["names"]
