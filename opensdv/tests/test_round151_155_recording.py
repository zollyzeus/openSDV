"""Rounds 151-155: Recording — session tags, trigger, playback speed, merge, stats."""
import io
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def session_id(client):
    r = client.post("/api/v1/can/recording/sessions", json={"name": "test-151"})
    assert r.status_code == 201
    return r.get_json()["id"]


# ── Round 151: session tags ────────────────────────────────────────────────────

def test_patch_tags_returns_200(client, session_id):
    r = client.patch(f"/api/v1/can/recording/sessions/{session_id}",
                     json={"tags": {"env": "ci", "build": "42"}})
    assert r.status_code == 200


def test_patch_tags_reflected_in_describe(client, session_id):
    client.patch(f"/api/v1/can/recording/sessions/{session_id}",
                 json={"tags": {"env": "ci"}})
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}")
    assert r.status_code == 200
    assert r.get_json()["tags"]["env"] == "ci"


def test_patch_tags_merges_existing(client, session_id):
    client.patch(f"/api/v1/can/recording/sessions/{session_id}", json={"tags": {"a": "1"}})
    client.patch(f"/api/v1/can/recording/sessions/{session_id}", json={"tags": {"b": "2"}})
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}")
    tags = r.get_json()["tags"]
    assert tags.get("a") == "1" and tags.get("b") == "2"


def test_patch_tags_unknown_session(client):
    r = client.patch("/api/v1/can/recording/sessions/nonexistent",
                     json={"tags": {"k": "v"}})
    assert r.status_code == 404


def test_patch_tags_invalid_type(client, session_id):
    r = client.patch(f"/api/v1/can/recording/sessions/{session_id}",
                     json={"tags": "not-a-dict"})
    assert r.status_code == 400


def test_create_session_with_tags(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "tagged-session", "tags": {"suite": "smoke"}})
    assert r.status_code == 201
    assert r.get_json()["tags"]["suite"] == "smoke"


# ── Round 152: trigger-based recording ────────────────────────────────────────

def test_set_trigger_returns_200(client):
    r = client.post("/api/v1/can/recording/trigger",
                    json={"start": {"signal": "EngineOn", "value": 1},
                          "stop": {"signal": "EngineOn", "value": 0}})
    assert r.status_code == 200


def test_set_trigger_reflects_conditions(client):
    client.post("/api/v1/can/recording/trigger",
                json={"start": {"signal": "Speed", "gt": 0}})
    r = client.get("/api/v1/can/recording/trigger")
    assert r.status_code == 200
    data = r.get_json()
    assert data["trigger"]["start"]["signal"] == "Speed"


def test_get_trigger_default_empty(client):
    r = client.get("/api/v1/can/recording/trigger")
    assert r.status_code == 200
    data = r.get_json()
    assert "trigger" in data


def test_trigger_stop_condition(client):
    r = client.post("/api/v1/can/recording/trigger",
                    json={"stop": {"signal": "BrakePressure", "gt": 80}})
    assert r.status_code == 200
    assert r.get_json()["trigger"]["stop"]["signal"] == "BrakePressure"


# ── Round 153: playback speed control ─────────────────────────────────────────

def test_patch_replay_unknown_session(client):
    r = client.patch("/api/v1/can/replay/nonexistent", json={"speed": 2.0})
    assert r.status_code == 404


def test_patch_replay_invalid_speed(client):
    # Upload a minimal ASC replay first
    asc = b"date Mon Jan  1 00:00:00 2024\nbase hex  timestamps absolute\n"
    r = client.post("/api/v1/can/replay",
                    data={"file": (io.BytesIO(asc), "test.asc"), "speed": "1.0"},
                    content_type="multipart/form-data")
    if r.status_code != 201:
        pytest.skip("replay upload not available in this test environment")
    sid = r.get_json()["id"]
    r2 = client.patch(f"/api/v1/can/replay/{sid}", json={"speed": "not-a-number"})
    assert r2.status_code == 400


# ── Round 154: session merge ───────────────────────────────────────────────────

def _make_session(client, name):
    r = client.post("/api/v1/can/recording/sessions", json={"name": name})
    assert r.status_code == 201
    sid = r.get_json()["id"]
    client.post(f"/api/v1/can/recording/sessions/{sid}/stop")
    return sid


def test_merge_returns_201(client):
    s1 = _make_session(client, "merge-a")
    s2 = _make_session(client, "merge-b")
    r = client.post("/api/v1/can/recording/sessions/merge",
                    json={"session_ids": [s1, s2], "name": "merged-ab"})
    assert r.status_code == 201


def test_merge_produces_new_session(client):
    s1 = _make_session(client, "merge-c")
    s2 = _make_session(client, "merge-d")
    r = client.post("/api/v1/can/recording/sessions/merge",
                    json={"session_ids": [s1, s2], "name": "merged-cd"})
    data = r.get_json()
    assert data["name"] == "merged-cd"
    assert data["id"] not in (s1, s2)


def test_merge_missing_session_ids(client):
    r = client.post("/api/v1/can/recording/sessions/merge", json={"name": "bad"})
    assert r.status_code == 400


def test_merge_empty_session_ids(client):
    r = client.post("/api/v1/can/recording/sessions/merge",
                    json={"session_ids": [], "name": "empty"})
    assert r.status_code == 400


def test_merge_unknown_ids_still_creates(client):
    r = client.post("/api/v1/can/recording/sessions/merge",
                    json={"session_ids": ["nonexistent-a", "nonexistent-b"],
                          "name": "ghost-merge"})
    assert r.status_code == 201


# ── Round 155: recording statistics ──────────────────────────────────────────

def test_stats_returns_200(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/stats")
    assert r.status_code == 200


def test_stats_shape(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/stats")
    data = r.get_json()
    for key in ("frame_count", "signal_count", "channels", "duration_s"):
        assert key in data, f"missing key: {key}"


def test_stats_zero_for_empty_session(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/stats")
    data = r.get_json()
    assert data["frame_count"] == 0
    assert data["signal_count"] == 0


def test_stats_unknown_session(client):
    r = client.get("/api/v1/can/recording/sessions/nonexistent/stats")
    assert r.status_code == 404
