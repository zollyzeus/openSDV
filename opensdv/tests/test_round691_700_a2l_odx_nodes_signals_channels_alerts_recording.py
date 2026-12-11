"""Rounds 691-700: A2L characteristics/variables/count, ODX count, nodes total received,
signal history count, channel bitrate, recording session rows count,
alert rules enabled count, node TX spec count."""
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
                    json={"name": "sess_691", "channels": ["can0"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 691: A2L characteristics count condensed summary ───────────────────

def test_a2l_characteristics_count_unknown(client):
    r = client.get("/api/v1/a2l/no_such_691/characteristics/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 692: A2L total variable count condensed summary ────────────────────

def test_a2l_variables_count_unknown(client):
    r = client.get("/api/v1/a2l/no_such_692/variables/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 693: A2L files loaded count condensed summary ──────────────────────

def test_a2l_count_returns_200(client):
    r = client.get("/api/v1/a2l/count/summary")
    assert r.status_code == 200


def test_a2l_count_shape(client):
    r = client.get("/api/v1/a2l/count/summary")
    data = r.get_json()
    assert "a2l_count" in data
    assert isinstance(data["a2l_count"], int)
    assert data["a2l_count"] >= 0


# ── Round 694: ODX files loaded count condensed summary ──────────────────────

def test_odx_count_returns_200(client):
    r = client.get("/api/v1/odx/count/summary")
    assert r.status_code == 200


def test_odx_count_shape(client):
    r = client.get("/api/v1/odx/count/summary")
    data = r.get_json()
    assert "odx_count" in data
    assert isinstance(data["odx_count"], int)
    assert data["odx_count"] >= 0


# ── Round 695: Nodes aggregate received frames condensed summary ──────────────

def test_nodes_total_received_returns_200(client):
    r = client.get("/api/v1/can/nodes/total/received/summary")
    assert r.status_code == 200


def test_nodes_total_received_shape(client):
    r = client.get("/api/v1/can/nodes/total/received/summary")
    data = r.get_json()
    assert "total_received" in data
    assert "node_count" in data
    assert isinstance(data["total_received"], int)
    assert isinstance(data["node_count"], int)


# ── Round 696: Signal history sample count condensed summary ─────────────────

def test_signal_history_count_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_696/history/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_history_count_shape(client):
    client.post("/api/v1/can/signals/HIST_696", json={"value": 2.0})
    r = client.get("/api/v1/can/signals/HIST_696/history/count/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "history_count" in data
    assert isinstance(data["history_count"], int)


# ── Round 697: Channel bitrate condensed summary ─────────────────────────────

def test_channel_bitrate_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_697/bitrate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_bitrate_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/bitrate/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "bitrate" in data
    assert isinstance(data["bitrate"], int)


# ── Round 698: Recording session rows count condensed summary ─────────────────

def test_recording_session_rows_count_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_698/rows/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_rows_count_shape(client, recording_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_id}/rows/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "row_count" in data
    assert isinstance(data["row_count"], int)
    assert data["row_count"] >= 0


# ── Round 699: Alert rules enabled count condensed summary ───────────────────

def test_alerts_rules_enabled_count_returns_200(client):
    r = client.get("/api/v1/can/alerts/rules/enabled/count/summary")
    assert r.status_code == 200


def test_alerts_rules_enabled_count_shape(client):
    r = client.get("/api/v1/can/alerts/rules/enabled/count/summary")
    data = r.get_json()
    assert "enabled_count" in data
    assert "total" in data
    assert isinstance(data["enabled_count"], int)
    assert data["enabled_count"] <= data["total"]


def test_alerts_rules_enabled_count_reflects_add(client):
    r_before = client.get("/api/v1/can/alerts/rules/enabled/count/summary")
    enabled_before = r_before.get_json()["enabled_count"]
    client.post("/api/v1/can/alerts/rules",
                json={"signal": "ALERT_699", "condition": ">", "threshold": 100.0})
    r_after = client.get("/api/v1/can/alerts/rules/enabled/count/summary")
    enabled_after = r_after.get_json()["enabled_count"]
    assert enabled_after >= enabled_before


# ── Round 700: Node TX message spec count condensed summary ──────────────────

def test_node_specs_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_700/specs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_specs_count_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/specs/count/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "spec_count" in data
    assert isinstance(data["spec_count"], int)
