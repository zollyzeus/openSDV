"""Rounds 661-670: node received count, peak TX fps, CAN FD mode, error state,
RX message count, signal stats min/max, nodes canfd count,
channel listeners list, signal stats sample count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 661: Node received frame count condensed summary ────────────────────

def test_node_received_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_661/received/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_received_count_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/received/count/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "received" in data
    assert isinstance(data["received"], int)


# ── Round 662: Node peak TX fps condensed summary ────────────────────────────

def test_node_tx_rate_peak_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_662/tx-rate/peak/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_tx_rate_peak_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/tx-rate/peak/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "fps_peak" in data
    assert isinstance(data["fps_peak"], (int, float))


# ── Round 663: Node CAN FD mode condensed summary ────────────────────────────

def test_node_canfd_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_663/canfd/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_canfd_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/canfd/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "canfd" in data
    assert isinstance(data["canfd"], bool)


# ── Round 664: Node error state condensed summary ────────────────────────────

def test_node_errors_state_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_664/errors/state/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_errors_state_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/errors/state/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "error_state" in data
    assert isinstance(data["error_state"], str)


# ── Round 665: Node RX message spec count condensed summary ──────────────────

def test_node_rx_messages_count_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_665/rx-messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_rx_messages_count_shape(client):
    r = client.get("/api/v1/can/nodes/ecu0/rx-messages/count/summary")
    if r.status_code == 404:
        pytest.skip("ecu0 not in test environment")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "rx_message_count" in data
    assert isinstance(data["rx_message_count"], int)


# ── Round 666: Signal session stats minimum condensed summary ─────────────────

def test_signal_stats_min_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_666/stats/min/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_stats_min_shape(client):
    client.post("/api/v1/can/signals/MIN_666", json={"value": 3.0})
    r = client.get("/api/v1/can/signals/MIN_666/stats/min/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "min" in data
    assert "sample_count" in data


# ── Round 667: Signal session stats maximum condensed summary ─────────────────

def test_signal_stats_max_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_667/stats/max/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_stats_max_shape(client):
    client.post("/api/v1/can/signals/MAX_667", json={"value": 7.0})
    r = client.get("/api/v1/can/signals/MAX_667/stats/max/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "max" in data
    assert "sample_count" in data


# ── Round 668: Nodes with CAN FD count condensed summary ──────────────────────

def test_nodes_canfd_count_returns_200(client):
    r = client.get("/api/v1/can/nodes/canfd/count/summary")
    assert r.status_code == 200


def test_nodes_canfd_count_shape(client):
    r = client.get("/api/v1/can/nodes/canfd/count/summary")
    data = r.get_json()
    assert "canfd_count" in data
    assert "total" in data
    assert isinstance(data["canfd_count"], int)
    assert data["canfd_count"] <= data["total"]


# ── Round 669: Channel listeners list condensed summary ──────────────────────

def test_channel_listeners_list_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_669/listeners/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_listeners_list_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/listeners/list/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "listener_count" in data
    assert "listeners" in data
    assert isinstance(data["listeners"], list)
    assert data["listener_count"] == len(data["listeners"])


# ── Round 670: Signal session stats sample count condensed summary ────────────

def test_signal_stats_sample_count_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_670/stats/sample-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_stats_sample_count_shape(client):
    client.post("/api/v1/can/signals/SC_670", json={"value": 1.0})
    r = client.get("/api/v1/can/signals/SC_670/stats/sample-count/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert isinstance(data["sample_count"], int)
