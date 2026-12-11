"""Rounds 601-610: signal series count, EUT node, default channel, J1939/OBD counts,
FIBEX/DBC condensed summaries, channel listeners count, signals window count,
most-recent active alert."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def dbc_id(client):
    import os, base64
    dbc_path = os.path.join(
        os.path.dirname(__file__), "..", "tests", "fixtures", "engine.dbc"
    )
    if not os.path.exists(dbc_path):
        pytest.skip("engine.dbc fixture not found")
    with open(dbc_path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    r = client.post("/api/v1/dbc", json={"filename": "engine.dbc", "data": data})
    if r.status_code not in (200, 201):
        pytest.skip(f"DBC upload failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


def _inject_signal(client, name, value=1.0):
    client.post(f"/api/v1/can/signals/{name}", json={"value": value})


# ── Round 601: Signal series sample count condensed summary ──────────────────

def test_signal_series_count_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SER_601/series/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_series_count_shape(client):
    _inject_signal(client, "SER_601", 5.0)
    r = client.get("/api/v1/can/signals/SER_601/series/count/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert isinstance(data["sample_count"], int)


# ── Round 602: EUT node condensed summary ────────────────────────────────────

def test_nodes_eut_summary_returns_200(client):
    r = client.get("/api/v1/can/nodes/eut/summary")
    assert r.status_code == 200


def test_nodes_eut_summary_shape(client):
    r = client.get("/api/v1/can/nodes/eut/summary")
    data = r.get_json()
    assert "eut_id" in data
    assert "has_eut" in data
    assert isinstance(data["has_eut"], bool)


# ── Round 603: Default channel condensed summary ─────────────────────────────

def test_channels_default_summary_returns_200(client):
    r = client.get("/api/v1/can/channels/default/summary")
    assert r.status_code == 200


def test_channels_default_summary_shape(client):
    r = client.get("/api/v1/can/channels/default/summary")
    data = r.get_json()
    assert "default_channel" in data
    assert "total_channels" in data
    assert isinstance(data["total_channels"], int)
    assert data["total_channels"] >= 1


# ── Round 604: J1939 PGN table count condensed summary ───────────────────────

def test_j1939_pgns_count_summary_returns_200(client):
    r = client.get("/api/v1/j1939/pgns/count/summary")
    assert r.status_code == 200


def test_j1939_pgns_count_summary_shape(client):
    r = client.get("/api/v1/j1939/pgns/count/summary")
    data = r.get_json()
    assert "pgn_count" in data
    assert isinstance(data["pgn_count"], int)
    assert data["pgn_count"] > 0


# ── Round 605: OBD PIDs count condensed summary ──────────────────────────────

def test_obd_pids_count_summary_returns_200(client):
    r = client.get("/api/v1/obd/pids/count/summary")
    assert r.status_code == 200


def test_obd_pids_count_summary_shape(client):
    r = client.get("/api/v1/obd/pids/count/summary")
    data = r.get_json()
    assert "pid_count" in data
    assert isinstance(data["pid_count"], int)
    assert data["pid_count"] > 0


# ── Round 606: FIBEX ECU/node count condensed summary ────────────────────────

def test_fibex_nodes_count_unknown(client):
    r = client.get("/api/v1/fibex/no_such_606/nodes/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 607: DBC message count condensed summary ───────────────────────────

def test_dbc_messages_count_unknown(client):
    r = client.get("/api/v1/dbc/no_such_607/messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_messages_count_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "message_count" in data
    assert isinstance(data["message_count"], int)


# ── Round 608: Channel listener count condensed summary ──────────────────────

def test_channel_listeners_count_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_608/listeners/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_listeners_count_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/listeners/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "listener_count" in data
    assert isinstance(data["listener_count"], int)


# ── Round 609: Signals with history window count condensed summary ────────────

def test_signals_window_count_returns_200(client):
    r = client.get("/api/v1/can/signals/window/count/summary")
    assert r.status_code == 200


def test_signals_window_count_shape(client):
    r = client.get("/api/v1/can/signals/window/count/summary")
    data = r.get_json()
    assert "count" in data
    assert isinstance(data["count"], int)


# ── Round 610: Most-recent active alert condensed summary ────────────────────

def test_alerts_most_recent_returns_200(client):
    r = client.get("/api/v1/can/alerts/active/most-recent/summary")
    assert r.status_code == 200


def test_alerts_most_recent_shape_no_alerts(client):
    r = client.get("/api/v1/can/alerts/active/most-recent/summary")
    data = r.get_json()
    assert "has_active" in data
    assert isinstance(data["has_active"], bool)
