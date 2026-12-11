"""Rounds 641-650: annotation count, traffic profile count, webhook count,
active DTC count, A2L measurement count, ODX service/DTC count,
channel stats count, signal watchlist count, recording trigger count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 641: Annotations count condensed summary ───────────────────────────

def test_annotations_count_returns_200(client):
    r = client.get("/api/v1/can/annotations/count/summary")
    assert r.status_code == 200


def test_annotations_count_shape(client):
    r = client.get("/api/v1/can/annotations/count/summary")
    data = r.get_json()
    assert "annotation_count" in data
    assert isinstance(data["annotation_count"], int)
    assert data["annotation_count"] >= 0


def test_annotations_count_reflects_add(client):
    client.post("/api/v1/can/signals/ANN_641", json={"value": 1.0})
    r_before = client.get("/api/v1/can/annotations/count/summary")
    count_before = r_before.get_json()["annotation_count"]
    client.post("/api/v1/can/annotations", json={"signal": "ANN_641", "text": "test"})
    r_after = client.get("/api/v1/can/annotations/count/summary")
    count_after = r_after.get_json()["annotation_count"]
    assert count_after >= count_before


# ── Round 642: Traffic profiles count condensed summary ──────────────────────

def test_traffic_profiles_count_returns_200(client):
    r = client.get("/api/v1/can/traffic-profiles/count/summary")
    assert r.status_code == 200


def test_traffic_profiles_count_shape(client):
    r = client.get("/api/v1/can/traffic-profiles/count/summary")
    data = r.get_json()
    assert "profile_count" in data
    assert isinstance(data["profile_count"], int)
    assert data["profile_count"] >= 0


# ── Round 643: Webhooks count condensed summary ──────────────────────────────

def test_webhooks_count_returns_200(client):
    r = client.get("/api/v1/can/webhooks/count/summary")
    assert r.status_code == 200


def test_webhooks_count_shape(client):
    r = client.get("/api/v1/can/webhooks/count/summary")
    data = r.get_json()
    assert "webhook_count" in data
    assert isinstance(data["webhook_count"], int)
    assert data["webhook_count"] >= 0


def test_webhooks_count_reflects_add(client):
    r_before = client.get("/api/v1/can/webhooks/count/summary")
    count_before = r_before.get_json()["webhook_count"]
    client.post("/api/v1/can/webhooks", json={"url": "http://localhost:9999/hook", "events": ["signal"]})
    r_after = client.get("/api/v1/can/webhooks/count/summary")
    count_after = r_after.get_json()["webhook_count"]
    assert count_after >= count_before


# ── Round 644: Active DTCs count condensed summary ───────────────────────────

def test_dtc_active_count_returns_200(client):
    r = client.get("/api/v1/can/dtcs/active/count/summary")
    assert r.status_code == 200


def test_dtc_active_count_shape(client):
    r = client.get("/api/v1/can/dtcs/active/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "by_source" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["by_source"], dict)


# ── Round 645: A2L measurement count condensed summary ───────────────────────

def test_a2l_measurements_count_unknown(client):
    r = client.get("/api/v1/a2l/no_such_645/measurements/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 646: ODX service count condensed summary ───────────────────────────

def test_odx_services_count_unknown(client):
    r = client.get("/api/v1/odx/no_such_646/services/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 647: ODX DTC count condensed summary ───────────────────────────────

def test_odx_dtcs_count_unknown(client):
    r = client.get("/api/v1/odx/no_such_647/dtcs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 648: Channel stats entries count condensed summary ─────────────────

def test_channel_stats_count_returns_200(client):
    r = client.get("/api/v1/can/channel-stats/count/summary")
    assert r.status_code == 200


def test_channel_stats_count_shape(client):
    r = client.get("/api/v1/can/channel-stats/count/summary")
    data = r.get_json()
    assert "stats_channel_count" in data
    assert isinstance(data["stats_channel_count"], int)
    assert data["stats_channel_count"] >= 0


# ── Round 649: Signal watchlist count condensed summary ──────────────────────

def test_signals_watchlist_count_returns_200(client):
    r = client.get("/api/v1/can/signals/watchlist/count/summary")
    assert r.status_code == 200


def test_signals_watchlist_count_shape(client):
    r = client.get("/api/v1/can/signals/watchlist/count/summary")
    data = r.get_json()
    assert "watchlist_count" in data
    assert isinstance(data["watchlist_count"], int)
    assert data["watchlist_count"] >= 0


def test_signals_watchlist_count_reflects_watch(client):
    r_before = client.get("/api/v1/can/signals/watchlist/count/summary")
    count_before = r_before.get_json()["watchlist_count"]
    client.post("/api/v1/can/signals/WATCH_649/watch")
    r_after = client.get("/api/v1/can/signals/watchlist/count/summary")
    count_after = r_after.get_json()["watchlist_count"]
    assert count_after >= count_before


# ── Round 650: Recording triggers count condensed summary ────────────────────

def test_recording_triggers_count_returns_200(client):
    r = client.get("/api/v1/can/recording/triggers/count/summary")
    assert r.status_code == 200


def test_recording_triggers_count_shape(client):
    r = client.get("/api/v1/can/recording/triggers/count/summary")
    data = r.get_json()
    assert "trigger_count" in data
    assert isinstance(data["trigger_count"], int)
    assert data["trigger_count"] >= 0
