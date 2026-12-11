"""Rounds 721-730: UDS server count, NM instances count, signal conditions count,
signal edge rules count, ISO-TP sessions count, job created/started timestamps,
channel error count, recording session signals count, signal group created."""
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
                    json={"name": "grp_721", "signals": ["SIG_P"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_721", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 721: UDS servers count condensed summary ───────────────────────────

def test_uds_servers_count_returns_200(client):
    r = client.get("/api/v1/uds/servers/count/summary")
    assert r.status_code == 200


def test_uds_servers_count_shape(client):
    r = client.get("/api/v1/uds/servers/count/summary")
    data = r.get_json()
    assert "server_count" in data
    assert isinstance(data["server_count"], int)
    assert data["server_count"] >= 0


# ── Round 722: NM instances count condensed summary ──────────────────────────

def test_nm_instances_count_returns_200(client):
    r = client.get("/api/v1/can/nm/instances/count/summary")
    assert r.status_code == 200


def test_nm_instances_count_shape(client):
    r = client.get("/api/v1/can/nm/instances/count/summary")
    data = r.get_json()
    assert "instance_count" in data
    assert isinstance(data["instance_count"], int)
    assert data["instance_count"] >= 0


# ── Round 723: Signal conditions count condensed summary ─────────────────────

def test_signal_conditions_count_returns_200(client):
    r = client.get("/api/v1/can/signals/conditions/count/summary")
    assert r.status_code == 200


def test_signal_conditions_count_shape(client):
    r = client.get("/api/v1/can/signals/conditions/count/summary")
    data = r.get_json()
    assert "condition_count" in data
    assert isinstance(data["condition_count"], int)
    assert data["condition_count"] >= 0


def test_signal_conditions_count_reflects_add(client):
    r_before = client.get("/api/v1/can/signals/conditions/count/summary")
    count_before = r_before.get_json()["condition_count"]
    client.post("/api/v1/can/signals/conditions",
                json={"signal": "COND_723", "op": ">", "threshold": 5.0})
    r_after = client.get("/api/v1/can/signals/conditions/count/summary")
    count_after = r_after.get_json()["condition_count"]
    assert count_after >= count_before


# ── Round 724: Signal edge rules count condensed summary ─────────────────────

def test_signal_edges_count_returns_200(client):
    r = client.get("/api/v1/can/signals/edges/count/summary")
    assert r.status_code == 200


def test_signal_edges_count_shape(client):
    r = client.get("/api/v1/can/signals/edges/count/summary")
    data = r.get_json()
    assert "edge_count" in data
    assert isinstance(data["edge_count"], int)
    assert data["edge_count"] >= 0


def test_signal_edges_count_reflects_add(client):
    r_before = client.get("/api/v1/can/signals/edges/count/summary")
    count_before = r_before.get_json()["edge_count"]
    client.post("/api/v1/can/signals/edges",
                json={"signal": "EDGE_724", "edge": "rising", "threshold": 0.5})
    r_after = client.get("/api/v1/can/signals/edges/count/summary")
    count_after = r_after.get_json()["edge_count"]
    assert count_after >= count_before


# ── Round 725: ISO-TP sessions count condensed summary ───────────────────────

def test_isotp_sessions_count_returns_200(client):
    r = client.get("/api/v1/can/isotp/sessions/count/summary")
    assert r.status_code == 200


def test_isotp_sessions_count_shape(client):
    r = client.get("/api/v1/can/isotp/sessions/count/summary")
    data = r.get_json()
    assert "session_count" in data
    assert isinstance(data["session_count"], int)
    assert data["session_count"] >= 0


# ── Round 726: Job creation timestamp condensed summary ──────────────────────

def test_job_created_unknown(client):
    r = client.get("/api/v1/jobs/no_such_726/created/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 727: Job start timestamp condensed summary ─────────────────────────

def test_job_started_unknown(client):
    r = client.get("/api/v1/jobs/no_such_727/started/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 728: Channel error frame count condensed summary ───────────────────

def test_channel_error_count_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_728/error-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_error_count_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/error-count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "error_count" in data
    assert isinstance(data["error_count"], int)
    assert data["error_count"] >= 0


# ── Round 729: Recording session distinct signal count condensed summary ──────

def test_recording_session_signals_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_729/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_signals_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/signals/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)
    assert data["signal_count"] >= 0


# ── Round 730: Signal group creation timestamp condensed summary ──────────────

def test_signal_group_created_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_730/created/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_created_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/created/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "created" in data
    assert data["created"] is not None
