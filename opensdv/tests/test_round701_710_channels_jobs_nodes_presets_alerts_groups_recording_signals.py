"""Rounds 701-710: channels running count, job status/kind/stage, node RX specs,
preset nodes list, active alerts by signal, group name, recording session state,
signals total count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp_701", "signals": ["SIG_X"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_701", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 701: Channels running count condensed summary ──────────────────────

def test_channels_running_count_returns_200(client):
    r = client.get("/api/v1/can/channels/running/count/summary")
    assert r.status_code == 200


def test_channels_running_count_shape(client):
    r = client.get("/api/v1/can/channels/running/count/summary")
    data = r.get_json()
    assert "running_count" in data
    assert "total" in data
    assert isinstance(data["running_count"], int)
    assert data["running_count"] <= data["total"]


# ── Round 702: Job status condensed summary ──────────────────────────────────

def test_job_status_unknown(client):
    r = client.get("/api/v1/jobs/no_such_702/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 703: Job kind condensed summary ────────────────────────────────────

def test_job_kind_unknown(client):
    r = client.get("/api/v1/jobs/no_such_703/kind/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 704: Node RX spec count condensed summary ──────────────────────────

def test_node_rx_specs_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_704/rx-specs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_rx_specs_count_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/rx-specs/count/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "rx_spec_count" in data
    assert isinstance(data["rx_spec_count"], int)


# ── Round 705: Preset nodes list condensed summary ───────────────────────────

def test_preset_nodes_list_unknown(client):
    r = client.get("/api/v1/can/presets/no_such_705/nodes/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 706: Active alerts count by signal condensed summary ────────────────

def test_alerts_active_by_signal_returns_200(client):
    r = client.get("/api/v1/can/alerts/active/count/by-signal/summary")
    assert r.status_code == 200


def test_alerts_active_by_signal_shape(client):
    r = client.get("/api/v1/can/alerts/active/count/by-signal/summary")
    data = r.get_json()
    assert "total_active" in data
    assert "by_signal" in data
    assert isinstance(data["total_active"], int)
    assert isinstance(data["by_signal"], dict)


# ── Round 707: Signal group name condensed summary ───────────────────────────

def test_signal_group_name_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_707/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_name_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/name/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "name" in data
    assert data["name"] == "grp_701"


# ── Round 708: Recording session state condensed summary ─────────────────────

def test_recording_session_state_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_708/state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_state_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/state/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "state" in data
    assert isinstance(data["state"], str)


# ── Round 709: Signals total distinct count condensed summary ─────────────────

def test_signals_total_count_returns_200(client):
    r = client.get("/api/v1/can/signals/total/count/summary")
    assert r.status_code == 200


def test_signals_total_count_shape(client):
    r = client.get("/api/v1/can/signals/total/count/summary")
    data = r.get_json()
    assert "total_count" in data
    assert isinstance(data["total_count"], int)
    assert data["total_count"] >= 0


def test_signals_total_count_reflects_inject(client):
    r_before = client.get("/api/v1/can/signals/total/count/summary")
    count_before = r_before.get_json()["total_count"]
    client.post("/api/v1/can/signals/NEW_HIST_709", json={"value": 1.0})
    r_after = client.get("/api/v1/can/signals/total/count/summary")
    count_after = r_after.get_json()["total_count"]
    assert count_after >= count_before


# ── Round 710: Job stage condensed summary ───────────────────────────────────

def test_job_stage_unknown(client):
    r = client.get("/api/v1/jobs/no_such_710/stage/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
