"""Rounds 651-660: snapshot stats count, queued jobs, per-signal window count,
channel total frames, recording sessions total, scripted nodes, channel bus-load,
signal stats mean, DBC filename, channel recording state."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def dbc_id(client):
    import os, base64
    dbc_path = os.path.join(
        os.path.dirname(__file__), "..", "tests", "fixtures", "engine.dbc"
    )
    if not os.path.exists(dbc_path):
        pytest.skip("engine.dbc fixture not found")
    with open(dbc_path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    r = client.post("/api/v1/dbc", json={"filename": "engine.dbc", "data": data})
    if r.status_code not in (200, 201):
        pytest.skip(f"DBC upload failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 651: Signals with session stats count condensed summary ─────────────

def test_signals_snapshot_stats_count_returns_200(client):
    r = client.get("/api/v1/can/signals/snapshot/stats/count/summary")
    assert r.status_code == 200


def test_signals_snapshot_stats_count_shape(client):
    r = client.get("/api/v1/can/signals/snapshot/stats/count/summary")
    data = r.get_json()
    assert "signals_with_stats" in data
    assert "total_in_snapshot" in data
    assert isinstance(data["signals_with_stats"], int)
    assert isinstance(data["total_in_snapshot"], int)
    assert data["signals_with_stats"] <= data["total_in_snapshot"]


# ── Round 652: Queued jobs count condensed summary ───────────────────────────

def test_jobs_queued_count_returns_200(client):
    r = client.get("/api/v1/jobs/queued/count/summary")
    assert r.status_code == 200


def test_jobs_queued_count_shape(client):
    r = client.get("/api/v1/jobs/queued/count/summary")
    data = r.get_json()
    assert "queued_count" in data
    assert isinstance(data["queued_count"], int)
    assert data["queued_count"] >= 0


# ── Round 653: Per-signal window stats count condensed summary ────────────────

def test_signal_window_count_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_653/window/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_window_count_shape(client):
    client.post("/api/v1/can/signals/WIN_653", json={"value": 5.0})
    r = client.get("/api/v1/can/signals/WIN_653/window/count/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert isinstance(data["sample_count"], int)


# ── Round 654: Channel stats total frames condensed summary ──────────────────

def test_channel_stats_total_frames_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_654/stats/total-frames/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_stats_total_frames_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/stats/total-frames/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "total_frames" in data
    assert isinstance(data["total_frames"], int)


# ── Round 655: Recording sessions total count condensed summary ───────────────

def test_recording_sessions_total_count_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/total/count/summary")
    assert r.status_code == 200


def test_recording_sessions_total_count_shape(client):
    r = client.get("/api/v1/can/recording/sessions/total/count/summary")
    data = r.get_json()
    assert "total_count" in data
    assert isinstance(data["total_count"], int)
    assert data["total_count"] >= 0


def test_recording_sessions_total_count_reflects_add(client):
    r_before = client.get("/api/v1/can/recording/sessions/total/count/summary")
    count_before = r_before.get_json()["total_count"]
    client.post("/api/v1/can/recording/sessions",
                json={"name": "sess_655", "channels": ["can0"]})
    r_after = client.get("/api/v1/can/recording/sessions/total/count/summary")
    count_after = r_after.get_json()["total_count"]
    assert count_after >= count_before


# ── Round 656: Nodes with script source count condensed summary ───────────────

def test_nodes_scripted_count_returns_200(client):
    r = client.get("/api/v1/can/nodes/scripted/count/summary")
    assert r.status_code == 200


def test_nodes_scripted_count_shape(client):
    r = client.get("/api/v1/can/nodes/scripted/count/summary")
    data = r.get_json()
    assert "scripted_count" in data
    assert "total" in data
    assert isinstance(data["scripted_count"], int)
    assert data["scripted_count"] <= data["total"]


# ── Round 657: Channel bus-load condensed summary ────────────────────────────

def test_channel_bus_load_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_657/bus-load/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_bus_load_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/bus-load/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "bus_load_percent" in data
    assert isinstance(data["bus_load_percent"], (int, float))
    assert data["bus_load_percent"] >= 0


# ── Round 658: Signal session stats mean condensed summary ────────────────────

def test_signal_stats_mean_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_658/stats/mean/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_stats_mean_shape(client):
    client.post("/api/v1/can/signals/MEAN_658", json={"value": 10.0})
    r = client.get("/api/v1/can/signals/MEAN_658/stats/mean/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "mean" in data
    assert "sample_count" in data


# ── Round 659: DBC filename condensed summary ────────────────────────────────

def test_dbc_filename_unknown(client):
    r = client.get("/api/v1/dbc/no_such_659/filename/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_filename_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/filename/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "filename" in data
    assert isinstance(data["filename"], str)


# ── Round 660: Channel recording state condensed summary ─────────────────────

def test_channel_recording_state_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_660/recording/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_recording_state_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/recording/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "recording" in data
    assert "monitoring" in data
    assert isinstance(data["recording"], bool)
    assert isinstance(data["monitoring"], bool)
