"""Rounds 861-870: DBC messages list, traffic profiles list, signal groups list,
derived signals list, edge detector rules list, annotations list, A2L measurements list,
replay jobs list, stimuli list, recording session messages count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 861: DBC messages list condensed summary ────────────────────────────

def test_dbc_messages_list_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_861/messages/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 862: Traffic profiles list condensed summary ───────────────────────

def test_traffic_profiles_list_returns_200(client):
    r = client.get("/api/v1/can/traffic/profiles/list/summary")
    assert r.status_code == 200


def test_traffic_profiles_list_shape(client):
    r = client.get("/api/v1/can/traffic/profiles/list/summary")
    data = r.get_json()
    assert "profile_count" in data
    assert "profiles" in data
    assert isinstance(data["profile_count"], int)
    assert isinstance(data["profiles"], list)


# ── Round 863: Signal groups list condensed summary ──────────────────────────

def test_signal_groups_list_returns_200(client):
    r = client.get("/api/v1/can/signal-groups/list/summary")
    assert r.status_code == 200


def test_signal_groups_list_shape(client):
    r = client.get("/api/v1/can/signal-groups/list/summary")
    data = r.get_json()
    assert "group_count" in data
    assert "groups" in data
    assert isinstance(data["group_count"], int)
    assert isinstance(data["groups"], list)


# ── Round 864: Derived signals list condensed summary ────────────────────────

def test_derived_signals_list_returns_200(client):
    r = client.get("/api/v1/can/derived/signals/list/summary")
    assert r.status_code == 200


def test_derived_signals_list_shape(client):
    r = client.get("/api/v1/can/derived/signals/list/summary")
    data = r.get_json()
    assert "derived_count" in data
    assert "signals" in data
    assert isinstance(data["derived_count"], int)
    assert isinstance(data["signals"], list)


# ── Round 865: Edge detector rules list condensed summary ─────────────────────

def test_edge_detector_rules_list_returns_200(client):
    r = client.get("/api/v1/can/edge-detector/rules/list/summary")
    assert r.status_code == 200


def test_edge_detector_rules_list_shape(client):
    r = client.get("/api/v1/can/edge-detector/rules/list/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "rule_ids" in data
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["rule_ids"], list)


# ── Round 866: Annotations list condensed summary ────────────────────────────

def test_annotations_list_returns_200(client):
    r = client.get("/api/v1/can/annotations/list/summary")
    assert r.status_code == 200


def test_annotations_list_shape(client):
    r = client.get("/api/v1/can/annotations/list/summary")
    data = r.get_json()
    assert "annotation_count" in data
    assert "signals" in data
    assert isinstance(data["annotation_count"], int)
    assert isinstance(data["signals"], list)


# ── Round 867: A2L measurements list condensed summary ───────────────────────

def test_a2l_measurements_list_unknown(client):
    r = client.get("/api/v1/can/a2l/no_such_867/measurements/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 868: Replay jobs list condensed summary ────────────────────────────

def test_replay_jobs_list_returns_200(client):
    r = client.get("/api/v1/can/replay/jobs/list/summary")
    assert r.status_code == 200


def test_replay_jobs_list_shape(client):
    r = client.get("/api/v1/can/replay/jobs/list/summary")
    data = r.get_json()
    assert "replay_count" in data
    assert "replays" in data
    assert isinstance(data["replay_count"], int)
    assert isinstance(data["replays"], list)


# ── Round 869: Stimuli list condensed summary ─────────────────────────────────

def test_stimuli_list_returns_200(client):
    r = client.get("/api/v1/can/stimuli/list/summary")
    assert r.status_code == 200


def test_stimuli_list_shape(client):
    r = client.get("/api/v1/can/stimuli/list/summary")
    data = r.get_json()
    assert "stimulus_count" in data
    assert "stimuli" in data
    assert isinstance(data["stimulus_count"], int)
    assert isinstance(data["stimuli"], list)


# ── Round 870: Recording session messages count condensed summary ─────────────

def test_recording_session_messages_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_870/messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
