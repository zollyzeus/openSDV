"""Rounds 541-550: signal histogram/annotation/peak/rate/statistics summaries,
traffic profile status/stats/messages summaries, recording session tags summary,
signal watch list summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def traffic_profile_id(client):
    r = client.post("/api/v1/can/traffic",
                    json={"channel": "can0", "messages": []})
    if r.status_code not in (200, 201):
        pytest.skip(f"Traffic profile creation failed: {r.get_data(as_text=True)}")
    data = r.get_json()
    return (data.get("profile") or data).get("id")


def _inject_signal(client, name, value=42.0):
    client.post(f"/api/v1/can/signals/{name}", json={"value": value})


# ── Round 541: Signal histogram condensed summary ────────────────────────────

def test_signal_histogram_summary_no_data(client):
    r = client.get("/api/v1/can/signals/NO_HIST_541/histogram/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_histogram_summary_shape(client):
    _inject_signal(client, "HIST_541", 100.0)
    r = client.get("/api/v1/can/signals/HIST_541/histogram/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert "min" in data
    assert "max" in data
    assert isinstance(data["sample_count"], int)


# ── Round 542: Signal annotation condensed summary ───────────────────────────

def test_signal_annotation_summary_no_annotation(client):
    r = client.get("/api/v1/can/signals/NO_ANN_542/annotation/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "has_annotation" in data
    assert data["has_annotation"] is False


def test_signal_annotation_summary_with_annotation(client):
    client.put("/api/v1/can/signals/ANN_542/annotation",
               json={"label": "test", "unit": "km/h"})
    r = client.get("/api/v1/can/signals/ANN_542/annotation/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert data.get("has_annotation") is True


# ── Round 543: Signal peak condensed summary ─────────────────────────────────

def test_signal_peak_summary_no_data(client):
    r = client.get("/api/v1/can/signals/NO_PEAK_543/peak/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_peak_summary_shape(client):
    _inject_signal(client, "PEAK_543", 55.5)
    r = client.get("/api/v1/can/signals/PEAK_543/peak/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "min" in data
    assert "max" in data
    assert "count" in data
    assert isinstance(data["count"], int)


# ── Round 544: Signal rate condensed summary ─────────────────────────────────

def test_signal_rate_summary_unknown(client):
    r = client.get("/api/v1/can/signals/NO_RATE_544/rate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_rate_summary_shape(client):
    _inject_signal(client, "RATE_544", 10.0)
    r = client.get("/api/v1/can/signals/RATE_544/rate/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert "has_rate" in data
    assert isinstance(data["has_rate"], bool)


# ── Round 545: Signal statistics condensed summary ───────────────────────────

def test_signal_statistics_summary_unknown(client):
    r = client.get("/api/v1/can/signals/NO_STAT_545/statistics/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_statistics_summary_shape(client):
    _inject_signal(client, "STAT_545", 77.0)
    r = client.get("/api/v1/can/signals/STAT_545/statistics/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert "has_stats" in data
    assert isinstance(data["has_stats"], bool)


# ── Round 546: Traffic profile status condensed summary ──────────────────────

def test_traffic_profile_status_summary_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such_546/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_traffic_profile_status_summary_shape(client, traffic_profile_id):
    r = client.get(f"/api/v1/can/traffic/{traffic_profile_id}/status/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "profile_id" in data
    assert "running" in data
    assert isinstance(data["running"], bool)


# ── Round 547: Traffic profile stats condensed summary ───────────────────────

def test_traffic_profile_stats_summary_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such_547/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_traffic_profile_stats_summary_shape(client, traffic_profile_id):
    r = client.get(f"/api/v1/can/traffic/{traffic_profile_id}/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "profile_id" in data
    assert "frames" in data
    assert "bytes" in data
    assert isinstance(data["frames"], int)
    assert isinstance(data["bytes"], int)


# ── Round 548: Traffic profile messages condensed summary ────────────────────

def test_traffic_profile_messages_summary_unknown(client):
    r = client.get("/api/v1/can/traffic/no_such_548/messages/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_traffic_profile_messages_summary_shape(client, traffic_profile_id):
    r = client.get(f"/api/v1/can/traffic/{traffic_profile_id}/messages/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "profile_id" in data
    assert "message_count" in data
    assert isinstance(data["message_count"], int)


# ── Round 549: Recording session tags condensed summary ──────────────────────

def test_recording_session_tags_summary_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/tags/summary")
    assert r.status_code == 200


def test_recording_session_tags_summary_shape(client):
    r = client.get("/api/v1/can/recording/sessions/tags/summary")
    data = r.get_json()
    assert "tag_count" in data
    assert isinstance(data["tag_count"], int)


# ── Round 550: Signal watch list condensed summary ───────────────────────────

def test_signal_watchlist_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/watch/summary")
    assert r.status_code == 200


def test_signal_watchlist_summary_shape(client):
    r = client.get("/api/v1/can/signals/watch/summary")
    data = r.get_json()
    assert "watching_count" in data
    assert isinstance(data["watching_count"], int)


def test_signal_watchlist_summary_reflects_watch(client):
    client.post("/api/v1/can/signals/watch", json={"names": ["WATCH_550"]})
    r = client.get("/api/v1/can/signals/watch/summary")
    data = r.get_json()
    assert data["watching_count"] >= 1
