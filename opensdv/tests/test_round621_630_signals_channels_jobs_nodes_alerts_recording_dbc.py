"""Rounds 621-630: snapshot count, channel tail/seq, cancelled/failed job counts,
aggregate node TX, channels monitoring count, alert history count,
recording frame count, DBC search count, channel seq."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def recording_id(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "sess_621", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 621: Fresh snapshot signal count condensed summary ──────────────────

def test_signals_snapshot_count_returns_200(client):
    r = client.get("/api/v1/can/signals/snapshot/count/summary")
    assert r.status_code == 200


def test_signals_snapshot_count_shape(client):
    r = client.get("/api/v1/can/signals/snapshot/count/summary")
    data = r.get_json()
    assert "fresh_count" in data
    assert isinstance(data["fresh_count"], int)


# ── Round 622: Channel tail frame count condensed summary ─────────────────────

def test_channel_tail_count_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_622/tail/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_tail_count_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/tail/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "buffered_frames" in data
    assert isinstance(data["buffered_frames"], int)


# ── Round 623: Cancelled jobs count condensed summary ────────────────────────

def test_jobs_cancelled_count_returns_200(client):
    r = client.get("/api/v1/jobs/cancelled/count/summary")
    assert r.status_code == 200


def test_jobs_cancelled_count_shape(client):
    r = client.get("/api/v1/jobs/cancelled/count/summary")
    data = r.get_json()
    assert "cancelled_count" in data
    assert isinstance(data["cancelled_count"], int)


# ── Round 624: Failed jobs count condensed summary ───────────────────────────

def test_jobs_failed_count_returns_200(client):
    r = client.get("/api/v1/jobs/failed/count/summary")
    assert r.status_code == 200


def test_jobs_failed_count_shape(client):
    r = client.get("/api/v1/jobs/failed/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert isinstance(data["failed_count"], int)


# ── Round 625: Aggregate nodes TX frame count condensed summary ───────────────

def test_nodes_total_tx_returns_200(client):
    r = client.get("/api/v1/can/nodes/total/tx/summary")
    assert r.status_code == 200


def test_nodes_total_tx_shape(client):
    r = client.get("/api/v1/can/nodes/total/tx/summary")
    data = r.get_json()
    assert "total_sent" in data
    assert "node_count" in data
    assert isinstance(data["total_sent"], int)
    assert isinstance(data["node_count"], int)


# ── Round 626: Channels monitoring count condensed summary ────────────────────

def test_channels_monitoring_count_returns_200(client):
    r = client.get("/api/v1/can/channels/monitoring/count/summary")
    assert r.status_code == 200


def test_channels_monitoring_count_shape(client):
    r = client.get("/api/v1/can/channels/monitoring/count/summary")
    data = r.get_json()
    assert "monitoring_count" in data
    assert "total" in data
    assert isinstance(data["monitoring_count"], int)
    assert data["total"] >= 1


# ── Round 627: Alert history event count condensed summary ────────────────────

def test_alerts_history_count_returns_200(client):
    r = client.get("/api/v1/can/alerts/history/count/summary")
    assert r.status_code == 200


def test_alerts_history_count_shape(client):
    r = client.get("/api/v1/can/alerts/history/count/summary")
    data = r.get_json()
    assert "history_count" in data
    assert isinstance(data["history_count"], int)


# ── Round 628: Recording session frame count condensed summary ────────────────

def test_recording_frame_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_628/frame-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_frame_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/frame-count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "frame_count" in data
    assert isinstance(data["frame_count"], int)


# ── Round 629: DBC search result count condensed summary ─────────────────────

def test_dbc_search_count_returns_200(client):
    r = client.get("/api/v1/dbc/search/count/summary")
    assert r.status_code == 200


def test_dbc_search_count_shape(client):
    r = client.get("/api/v1/dbc/search/count/summary")
    data = r.get_json()
    assert "dbc_count" in data
    assert isinstance(data["dbc_count"], int)


# ── Round 630: Channel frame sequence counter condensed summary ───────────────

def test_channel_seq_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_630/seq/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_seq_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/seq/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "seq" in data
    assert isinstance(data["seq"], int)
