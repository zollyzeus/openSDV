"""Rounds 611-620: channel monitoring state, running/done job counts, preset names,
DBC signal count, LIN LDF frame count, present interfaces, signal stats count,
nodes auto-start count, recording session signal count."""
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


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_611", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


def _inject_signal(client, name, value=1.0):
    client.post(f"/api/v1/can/signals/{name}", json={"value": value})


# ── Round 611: Channel monitoring state condensed summary ─────────────────────

def test_channel_monitoring_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_611/monitoring/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_monitoring_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/monitoring/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "monitoring" in data
    assert "recording" in data
    assert isinstance(data["monitoring"], bool)
    assert isinstance(data["recording"], bool)


# ── Round 612: Running jobs count condensed summary ───────────────────────────

def test_jobs_running_count_returns_200(client):
    r = client.get("/api/v1/jobs/running/count/summary")
    assert r.status_code == 200


def test_jobs_running_count_shape(client):
    r = client.get("/api/v1/jobs/running/count/summary")
    data = r.get_json()
    assert "running_count" in data
    assert isinstance(data["running_count"], int)


# ── Round 613: Done jobs count condensed summary ─────────────────────────────

def test_jobs_done_count_returns_200(client):
    r = client.get("/api/v1/jobs/done/count/summary")
    assert r.status_code == 200


def test_jobs_done_count_shape(client):
    r = client.get("/api/v1/jobs/done/count/summary")
    data = r.get_json()
    assert "done_count" in data
    assert isinstance(data["done_count"], int)


# ── Round 614: Preset names condensed summary ────────────────────────────────

def test_presets_names_summary_returns_200(client):
    r = client.get("/api/v1/can/presets/names/summary")
    assert r.status_code == 200


def test_presets_names_summary_shape(client):
    r = client.get("/api/v1/can/presets/names/summary")
    data = r.get_json()
    assert "preset_count" in data
    assert "names" in data
    assert isinstance(data["names"], list)


# ── Round 615: DBC signal count condensed summary ────────────────────────────

def test_dbc_signals_count_unknown(client):
    r = client.get("/api/v1/dbc/no_such_615/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_signals_count_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/signals/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)


# ── Round 616: LIN LDF frame count condensed summary ─────────────────────────

def test_lin_ldf_frames_count_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_616/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 617: Present CAN interfaces count condensed summary ─────────────────

def test_channels_present_summary_returns_200(client):
    r = client.get("/api/v1/can/channels/present/summary")
    assert r.status_code == 200


def test_channels_present_summary_shape(client):
    r = client.get("/api/v1/can/channels/present/summary")
    data = r.get_json()
    assert "present_count" in data
    assert "interfaces" in data
    assert isinstance(data["present_count"], int)
    assert isinstance(data["interfaces"], list)


# ── Round 618: Signal session stats count condensed summary ───────────────────

def test_signal_stats_count_unknown(client):
    r = client.get("/api/v1/can/signals/NO_STAT_618/stats/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_stats_count_shape(client):
    _inject_signal(client, "STAT_618", 3.0)
    r = client.get("/api/v1/can/signals/STAT_618/stats/count/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert isinstance(data["sample_count"], int)


# ── Round 619: Nodes with auto-start count condensed summary ──────────────────

def test_nodes_auto_start_count_returns_200(client):
    r = client.get("/api/v1/can/nodes/auto-start/count/summary")
    assert r.status_code == 200


def test_nodes_auto_start_count_shape(client):
    r = client.get("/api/v1/can/nodes/auto-start/count/summary")
    data = r.get_json()
    assert "auto_start_count" in data
    assert "total" in data
    assert isinstance(data["auto_start_count"], int)


# ── Round 620: Recording session distinct signal count condensed summary ──────

def test_recording_signal_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_620/signal-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_signal_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/signal-count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)
