"""Rounds 671-680: node TEC/REC, node name, signal stats sum, node names list,
recording session tags count, node sent count, alerts total fired,
signals window batch count, channel latest frame."""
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
                    json={"name": "sess_671", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 671: Node TEC condensed summary ────────────────────────────────────

def test_node_tec_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_671/errors/tec/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_tec_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/errors/tec/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "tec" in data
    assert isinstance(data["tec"], int)


# ── Round 672: Node REC condensed summary ────────────────────────────────────

def test_node_rec_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_672/errors/rec/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_rec_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/errors/rec/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "rec" in data
    assert isinstance(data["rec"], int)


# ── Round 673: Node display name condensed summary ───────────────────────────

def test_node_name_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_673/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_name_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/name/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "name" in data


# ── Round 674: Signal session stats sum condensed summary ─────────────────────

def test_signal_stats_sum_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_674/stats/sum/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_stats_sum_shape(client):
    client.post("/api/v1/can/signals/SUM_674", json={"value": 5.0})
    r = client.get("/api/v1/can/signals/SUM_674/stats/sum/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sum" in data
    assert "sample_count" in data
    assert isinstance(data["sum"], (int, float))


# ── Round 675: Node names condensed summary ──────────────────────────────────

def test_nodes_names_summary_returns_200(client):
    r = client.get("/api/v1/can/nodes/names/summary")
    assert r.status_code == 200


def test_nodes_names_summary_shape(client):
    r = client.get("/api/v1/can/nodes/names/summary")
    data = r.get_json()
    assert "node_count" in data
    assert "names" in data
    assert isinstance(data["names"], list)
    assert data["node_count"] == len(data["names"])


# ── Round 676: Recording session tags count condensed summary ─────────────────

def test_recording_session_tags_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_676/tags/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_tags_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/tags/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "tag_count" in data
    assert isinstance(data["tag_count"], int)
    assert data["tag_count"] >= 0


# ── Round 677: Node sent frame count condensed summary ───────────────────────

def test_node_sent_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_677/sent/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_sent_count_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/sent/count/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "sent" in data
    assert isinstance(data["sent"], int)


# ── Round 678: Alerts total fired count condensed summary ─────────────────────

def test_alerts_total_fired_count_returns_200(client):
    r = client.get("/api/v1/can/alerts/total-fired/count/summary")
    assert r.status_code == 200


def test_alerts_total_fired_count_shape(client):
    r = client.get("/api/v1/can/alerts/total-fired/count/summary")
    data = r.get_json()
    assert "total_fired" in data
    assert isinstance(data["total_fired"], int)
    assert data["total_fired"] >= 0


# ── Round 679: Signals with active window data count condensed summary ─────────

def test_signals_window_batch_count_returns_200(client):
    r = client.get("/api/v1/can/signals/window/batch/count/summary")
    assert r.status_code == 200


def test_signals_window_batch_count_shape(client):
    r = client.get("/api/v1/can/signals/window/batch/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "total_known" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["total_known"], int)
    assert data["active_count"] <= data["total_known"]


# ── Round 680: Channel most-recent frame condensed summary ────────────────────

def test_channel_frames_latest_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_680/frames/latest/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_frames_latest_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/frames/latest/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "frame" in data
    assert "buffered_frames" in data
    assert isinstance(data["buffered_frames"], int)
