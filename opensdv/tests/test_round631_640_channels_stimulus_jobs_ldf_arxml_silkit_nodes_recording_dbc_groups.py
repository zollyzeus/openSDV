"""Rounds 631-640: recording channels count, stimulus running count, jobs total count,
LDF signal count, ARXML frame count, SIL-KIT vECU count, node frames count,
active recording sessions, DBC loaded timestamp, signal group ID by name."""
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
                    json={"name": "sess_631", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups", json={"name": "grp_631", "signals": []})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 631: Channels in recording mode count condensed summary ─────────────

def test_channels_recording_count_returns_200(client):
    r = client.get("/api/v1/can/channels/recording/count/summary")
    assert r.status_code == 200


def test_channels_recording_count_shape(client):
    r = client.get("/api/v1/can/channels/recording/count/summary")
    data = r.get_json()
    assert "recording_count" in data
    assert "total" in data
    assert isinstance(data["recording_count"], int)
    assert isinstance(data["total"], int)
    assert data["recording_count"] <= data["total"]


# ── Round 632: Stimulus running jobs count condensed summary ──────────────────

def test_stimulus_running_count_returns_200(client):
    r = client.get("/api/v1/can/stimulus/running/count/summary")
    assert r.status_code == 200


def test_stimulus_running_count_shape(client):
    r = client.get("/api/v1/can/stimulus/running/count/summary")
    data = r.get_json()
    assert "running_count" in data
    assert isinstance(data["running_count"], int)
    assert data["running_count"] >= 0


# ── Round 633: Jobs total count condensed summary ────────────────────────────

def test_jobs_total_count_returns_200(client):
    r = client.get("/api/v1/jobs/total/count/summary")
    assert r.status_code == 200


def test_jobs_total_count_shape(client):
    r = client.get("/api/v1/jobs/total/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_status" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["by_status"], dict)


# ── Round 634: LIN LDF signal count condensed summary ────────────────────────

def test_lin_ldf_signals_count_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_634/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 635: ARXML frame count condensed summary ───────────────────────────

def test_arxml_frames_count_unknown(client):
    r = client.get("/api/v1/arxml/no_such_635/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 636: SIL-KIT vECU mapping count condensed summary ──────────────────

def test_silkit_vecu_count_returns_200(client):
    r = client.get("/api/v1/silkit/vecu/count/summary")
    assert r.status_code == 200


def test_silkit_vecu_count_shape(client):
    r = client.get("/api/v1/silkit/vecu/count/summary")
    data = r.get_json()
    assert "vecu_count" in data
    assert isinstance(data["vecu_count"], int)
    assert data["vecu_count"] >= 0


# ── Round 637: CAN node TX frame spec count condensed summary ─────────────────

def test_node_frames_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_637/frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_frames_count_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/frames/count/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 node not present in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "frame_count" in data
    assert isinstance(data["frame_count"], int)


# ── Round 638: Active recording sessions condensed summary ────────────────────

def test_recording_sessions_active_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/active/summary")
    assert r.status_code == 200


def test_recording_sessions_active_shape(client):
    r = client.get("/api/v1/can/recording/sessions/active/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "total" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["total"], int)
    assert data["active_count"] <= data["total"]


def test_recording_sessions_active_reflects_session(client, recording_id):
    r = client.get("/api/v1/can/recording/sessions/active/summary")
    assert r.status_code == 200
    # session was just created — may or may not be in recording state, but total >= 1
    data = r.get_json()
    assert data["total"] >= 1


# ── Round 639: DBC loaded timestamp condensed summary ────────────────────────

def test_dbc_loaded_unknown(client):
    r = client.get("/api/v1/dbc/no_such_639/loaded/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_loaded_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/loaded/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "loaded" in data
    assert "filename" in data


# ── Round 640: Signal group ID by name condensed summary ─────────────────────

def test_signal_group_id_by_name_unknown(client):
    r = client.get("/api/v1/can/signals/groups/by-name/no_such_640/id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_id_by_name_shape(client, group_id):
    r = client.get("/api/v1/can/signals/groups/by-name/grp_631/id/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "id" in data
    assert data["id"] is not None
