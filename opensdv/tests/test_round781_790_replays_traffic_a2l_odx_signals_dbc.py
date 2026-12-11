"""Rounds 781-790: replays total-frames, traffic messages/errors, a2l measurements/characteristics,
odx params, derived signals count, signal annotations count, replay singular path, dbc message signals count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 781: Replays session total-frames condensed summary ─────────────────

def test_replays_total_frames_unknown(client):
    r = client.get("/api/v1/can/replays/no_such_781/total-frames/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 782: Traffic profile messages count condensed summary ───────────────

def test_traffic_messages_count_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such_782/messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 783: Traffic profile errors count condensed summary ─────────────────

def test_traffic_errors_count_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such_783/errors/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 784: A2L measurements names condensed summary ──────────────────────

def test_a2l_measurements_names_unknown(client):
    r = client.get("/api/v1/a2l/no_such_784/measurements/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 785: A2L characteristics list condensed summary ────────────────────

def test_a2l_characteristics_list_unknown(client):
    r = client.get("/api/v1/a2l/no_such_785/characteristics/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 786: ODX params count condensed summary ────────────────────────────

def test_odx_params_count_unknown(client):
    r = client.get("/api/v1/odx/no_such_786/params/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 787: Derived signals count condensed summary ───────────────────────

def test_derived_signals_count_returns_200(client):
    r = client.get("/api/v1/can/signals/derived/count/summary")
    assert r.status_code == 200


def test_derived_signals_count_shape(client):
    r = client.get("/api/v1/can/signals/derived/count/summary")
    data = r.get_json()
    assert "derived_count" in data
    assert isinstance(data["derived_count"], int)
    assert data["derived_count"] >= 0


# ── Round 788: Signal annotations count condensed summary ────────────────────

def test_signal_annotations_count_returns_200(client):
    r = client.get("/api/v1/can/signals/annotations/count/summary")
    assert r.status_code == 200


def test_signal_annotations_count_shape(client):
    r = client.get("/api/v1/can/signals/annotations/count/summary")
    data = r.get_json()
    assert "annotation_count" in data
    assert isinstance(data["annotation_count"], int)
    assert data["annotation_count"] >= 0


# ── Round 789: Replay session total-frames singular path ─────────────────────

def test_replay_singular_total_frames_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_789/total-frames/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 790: DBC message signals count condensed summary ───────────────────

def test_dbc_message_signals_count_unknown_dbc(client):
    r = client.get("/api/v1/dbc/no_such_790/messages/1/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_message_signals_count_shape(client):
    from opensdv.runtime import dbcs
    dbc_list = dbcs.list()
    if not dbc_list:
        pytest.skip("no DBCs loaded in test env")
    dbc_id = dbc_list[0]["id"]
    msgs = dbcs.messages(dbc_id)
    if not msgs:
        pytest.skip("no messages in first DBC")
    msg_id = msgs[0].get("id")
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages/{msg_id}/signals/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "msg_id" in data
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)
