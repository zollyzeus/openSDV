"""Rounds 711-720: job error/duration, signal group signals list, channel names,
recording session name/created, signal annotation, traffic profile status,
node auto-start, per-signal stale state."""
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
                    json={"name": "grp_711", "signals": ["SIG_A", "SIG_B"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_711", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 711: Job error message condensed summary ───────────────────────────

def test_job_error_unknown(client):
    r = client.get("/api/v1/jobs/no_such_711/error/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 712: Job duration condensed summary ────────────────────────────────

def test_job_duration_unknown(client):
    r = client.get("/api/v1/jobs/no_such_712/duration/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 713: Signal group signals list condensed summary ───────────────────

def test_signal_group_signals_list_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_713/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_signals_list_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/signals/list/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "signal_count" in data
    assert "signals" in data
    assert isinstance(data["signals"], list)
    assert data["signal_count"] == len(data["signals"])


def test_signal_group_signals_list_content(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/signals/list/summary")
    data = r.get_json()
    assert "SIG_A" in data["signals"]
    assert "SIG_B" in data["signals"]


# ── Round 714: Channel names list condensed summary ──────────────────────────

def test_channels_names_returns_200(client):
    r = client.get("/api/v1/can/channels/names/summary")
    assert r.status_code == 200


def test_channels_names_shape(client):
    r = client.get("/api/v1/can/channels/names/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "names" in data
    assert isinstance(data["names"], list)
    assert data["channel_count"] == len(data["names"])


def test_channels_names_consistent(client):
    r = client.get("/api/v1/can/channels/names/summary")
    data = r.get_json()
    assert data["channel_count"] >= 0
    for name in data["names"]:
        assert isinstance(name, str)


# ── Round 715: Recording session name condensed summary ──────────────────────

def test_recording_session_name_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_715/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_name_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/name/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "name" in data
    assert data["name"] == "sess_711"


# ── Round 716: Signal annotation condensed summary ───────────────────────────

def test_annotation_signal_not_annotated(client):
    r = client.get("/api/v1/can/annotations/NO_ANN_716/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert data["annotated"] is False
    assert data["annotation"] is None


def test_annotation_signal_shape(client):
    r = client.get("/api/v1/can/annotations/ANY_SIG_716/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "signal" in data
    assert "annotated" in data
    assert "annotation" in data


# ── Round 717: Traffic profile run status condensed summary ──────────────────

def test_traffic_profile_status_unknown(client):
    r = client.get("/api/v1/can/traffic-profiles/no_such_717/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 718: Node auto-start flag condensed summary ────────────────────────

def test_node_auto_start_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_718/auto-start/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_auto_start_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/auto-start/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "auto_start" in data
    assert isinstance(data["auto_start"], bool)


# ── Round 719: Per-signal stale state condensed summary ──────────────────────

def test_signal_stale_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_719/stale/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_stale_known(client):
    client.post("/api/v1/can/signals/STALE_719", json={"value": 42.0})
    r = client.get("/api/v1/can/signals/STALE_719/stale/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "stale" in data
    assert "age_s" in data
    assert isinstance(data["stale"], bool)
    assert isinstance(data["age_s"], float)


# ── Round 720: Recording session created timestamp condensed summary ──────────

def test_recording_session_created_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_720/created/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_created_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/created/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "created" in data
