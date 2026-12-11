"""Rounds 521-530: channel rate/messages/stats summaries, replay progress/metrics summaries,
log sources summary, J1939 PGN summary, channel message history summary,
signal replay status summary, channels compare summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def channel_name(client):
    r = client.get("/api/v1/channels")
    if r.status_code != 200:
        pytest.skip("channels listing unavailable")
    channels = r.get_json().get("channels", [])
    if not channels:
        pytest.skip("no channels available")
    return channels[0]["name"]


@pytest.fixture
def replay_session_id(client):
    r = client.post("/api/v1/can/replay",
                    json={"filename": "test521.asc"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Replay session creation failed: {r.get_data(as_text=True)}")
    data = r.get_json()
    return data.get("id") or data.get("session_id")


# ── Round 521: Channel frame rate condensed summary ───────────────────────────

def test_channel_rate_summary_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_521/rate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_rate_summary_shape(client, channel_name):
    r = client.get(f"/api/v1/can/channels/{channel_name}/rate/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "channel" in data
    assert "fps_now" in data
    assert "fps_peak" in data
    assert isinstance(data["fps_now"], (int, float))
    assert isinstance(data["fps_peak"], (int, float))


# ── Round 522: Channel messages condensed summary ─────────────────────────────

def test_channel_messages_summary_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_522/messages/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_messages_summary_shape(client, channel_name):
    r = client.get(f"/api/v1/can/channels/{channel_name}/messages/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "channel" in data
    assert "unique_ids" in data
    assert isinstance(data["unique_ids"], int)


# ── Round 523: Channel stats condensed summary (alt prefix) ───────────────────

def test_channels_stats_summary_unknown(client):
    r = client.get("/api/v1/channels/no_such_523/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channels_stats_summary_shape(client, channel_name):
    r = client.get(f"/api/v1/channels/{channel_name}/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "channel" in data
    assert "fps_now" in data
    assert "unique_ids" in data
    assert isinstance(data["unique_ids"], int)


# ── Round 524: Replay session progress condensed summary ─────────────────────

def test_replay_progress_summary_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_524/progress/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_replay_progress_summary_shape(client, replay_session_id):
    r = client.get(f"/api/v1/can/replay/{replay_session_id}/progress/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "status" in data
    assert "frames_sent" in data
    assert "total_frames" in data
    assert isinstance(data["frames_sent"], int)
    assert isinstance(data["total_frames"], int)


# ── Round 525: Replay session metrics condensed summary ──────────────────────

def test_replay_metrics_summary_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_525/metrics/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_replay_metrics_summary_shape(client, replay_session_id):
    r = client.get(f"/api/v1/can/replay/{replay_session_id}/metrics/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "status" in data
    assert "speed" in data
    assert "frames_sent" in data
    assert isinstance(data["speed"], (int, float))


# ── Round 526: Log sources condensed summary ─────────────────────────────────

def test_log_sources_summary_returns_200(client):
    r = client.get("/api/v1/can/log/sources/summary")
    assert r.status_code == 200


def test_log_sources_summary_shape(client):
    r = client.get("/api/v1/can/log/sources/summary")
    data = r.get_json()
    assert "source_count" in data
    assert isinstance(data["source_count"], int)


# ── Round 527: J1939 single PGN condensed summary ────────────────────────────

def test_j1939_pgn_summary_invalid(client):
    r = client.get("/api/v1/j1939/pgns/not_a_pgn/summary")
    assert r.status_code == 400


def test_j1939_pgn_summary_unknown(client):
    r = client.get("/api/v1/j1939/pgns/0xFFFF99/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_j1939_pgn_summary_shape(client):
    # PGN 65262 (0xFEEE) is Electronic Engine Temperature in J1939
    r = client.get("/api/v1/j1939/pgns/65262/summary")
    if r.status_code == 404:
        pytest.skip("PGN 65262 not in table")
    assert r.status_code == 200
    data = r.get_json()
    assert "pgn" in data
    assert "pgn_hex" in data
    assert "name" in data
    assert "spn_count" in data
    assert isinstance(data["spn_count"], int)


# ── Round 528: Channel message history condensed summary ─────────────────────

def test_channel_messages_history_summary_unknown(client):
    r = client.get("/api/v1/channels/no_such_528/messages/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_messages_history_summary_shape(client, channel_name):
    r = client.get(f"/api/v1/channels/{channel_name}/messages/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "channel" in data
    assert "total_frames" in data
    assert isinstance(data["total_frames"], int)


# ── Round 529: Signal replay status condensed summary ────────────────────────

def test_signal_replay_status_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/replay/status/summary")
    assert r.status_code == 200


def test_signal_replay_status_summary_shape(client):
    r = client.get("/api/v1/can/signals/replay/status/summary")
    data = r.get_json()
    assert "state" in data
    assert "sent" in data
    assert "total" in data
    assert isinstance(data["sent"], int)
    assert isinstance(data["total"], int)


# ── Round 530: Channels compare condensed summary ────────────────────────────

def test_channels_compare_summary_returns_200(client):
    r = client.get("/api/v1/channels/compare/summary")
    assert r.status_code == 200


def test_channels_compare_summary_shape(client):
    r = client.get("/api/v1/channels/compare/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "can_compare" in data
    assert isinstance(data["channel_count"], int)
    assert isinstance(data["can_compare"], bool)
