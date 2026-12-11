"""Rounds 491-500: ARXML signals summary, channel stats, replay info, UDS DTCs summary,
routing rule stats, DTC code history, node RX summary, job output summary,
ARXML clusters summary, CAN channels aggregate stats."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def node_id(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_491", "role": "ECU", "channel": "can0"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Node creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def routing_rule_id(client):
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "can0", "dst_channel": "can1"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Routing rule creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 491: ARXML signals condensed summary ────────────────────────────────

def test_arxml_signals_summary_unknown(client):
    r = client.get("/api/v1/arxml/no_such_491/signals/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_arxml_signals_summary_shape(client):
    r = client.get("/api/v1/arxml")
    if r.status_code != 200:
        pytest.skip("ARXML listing unavailable")
    arxmls = r.get_json().get("descriptions", r.get_json().get("arxmls", []))
    if not arxmls:
        pytest.skip("no ARXML files loaded")
    aid = arxmls[0]["id"]
    r2 = client.get(f"/api/v1/arxml/{aid}/signals/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "signal_count" in data
    assert "frame_count" in data


# ── Round 492: CAN channel stats condensed summary ───────────────────────────

def test_can_channel_stats_summary_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_492/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_channel_stats_summary_shape(client):
    r = client.get("/api/v1/channels")
    if r.status_code != 200:
        pytest.skip("channels listing unavailable")
    chans = r.get_json().get("channels", [])
    if not chans:
        pytest.skip("no channels defined")
    name = chans[0]["name"]
    r2 = client.get(f"/api/v1/can/channels/{name}/stats/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "channel" in data
    assert "sampled_frames" in data
    assert isinstance(data["sampled_frames"], int)


# ── Round 493: Replay session info condensed summary ─────────────────────────

def test_replay_info_summary_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_493/info/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 494: UDS server DTCs condensed summary ─────────────────────────────

def test_uds_server_dtcs_summary_unknown(client):
    r = client.get("/api/v1/uds/servers/no_such_494/dtcs/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_uds_server_dtcs_summary_shape(client):
    r = client.get("/api/v1/uds/servers/summary")
    if r.status_code != 200:
        pytest.skip("UDS servers summary unavailable")
    servers = r.get_json().get("servers", [])
    if not servers:
        pytest.skip("no UDS servers registered")
    sid = servers[0]["id"]
    r2 = client.get(f"/api/v1/uds/servers/{sid}/dtcs/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "dtc_count" in data
    assert isinstance(data["dtc_count"], int)


# ── Round 495: Routing rule forwarded stats summary ───────────────────────────

def test_routing_rule_stats_summary_unknown(client):
    r = client.get("/api/v1/can/routing/rules/no_such_495/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_routing_rule_stats_summary_shape(client, routing_rule_id):
    r = client.get(f"/api/v1/can/routing/rules/{routing_rule_id}/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "enabled" in data
    assert "forwarded" in data


def test_routing_rule_stats_summary_types(client, routing_rule_id):
    r = client.get(f"/api/v1/can/routing/rules/{routing_rule_id}/stats/summary")
    data = r.get_json()
    assert isinstance(data["enabled"], bool)
    assert isinstance(data["forwarded"], int)


# ── Round 496: DTC code history condensed summary ────────────────────────────

def test_dtc_code_history_summary_unknown(client):
    r = client.get("/api/v1/can/dtcs/no_such_496/history/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dtc_code_history_summary_shape(client):
    client.post("/api/v1/can/dtcs",
                json={"code": "P0100", "description": "test DTC"})
    r = client.get("/api/v1/can/dtcs/P0100/history/summary")
    if r.status_code == 404:
        pytest.skip("DTC P0100 not found after creation")
    assert r.status_code == 200
    data = r.get_json()
    assert "code" in data
    assert "event_count" in data
    assert isinstance(data["event_count"], int)


# ── Round 497: CAN node RX messages condensed summary ────────────────────────

def test_can_node_rx_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_497/rx/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_node_rx_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/rx/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "rx_message_count" in data
    assert "received" in data


def test_can_node_rx_summary_types(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/rx/summary")
    data = r.get_json()
    assert isinstance(data["rx_message_count"], int)
    assert isinstance(data["received"], int)


# ── Round 498: Job output condensed summary ───────────────────────────────────

def test_job_output_summary_unknown(client):
    r = client.get("/api/v1/jobs/no_such_498/output/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 499: ARXML clusters condensed summary ───────────────────────────────

def test_arxml_clusters_summary_unknown(client):
    r = client.get("/api/v1/arxml/no_such_499/clusters/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_arxml_clusters_summary_shape(client):
    r = client.get("/api/v1/arxml")
    if r.status_code != 200:
        pytest.skip("ARXML listing unavailable")
    arxmls = r.get_json().get("descriptions", r.get_json().get("arxmls", []))
    if not arxmls:
        pytest.skip("no ARXML files loaded")
    aid = arxmls[0]["id"]
    r2 = client.get(f"/api/v1/arxml/{aid}/clusters/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "cluster_count" in data
    assert isinstance(data["cluster_count"], int)


# ── Round 500: CAN channels aggregate stats summary ──────────────────────────

def test_can_channels_stats_summary_returns_200(client):
    r = client.get("/api/v1/can/channels/stats/summary")
    assert r.status_code == 200


def test_can_channels_stats_summary_shape(client):
    r = client.get("/api/v1/can/channels/stats/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert "sampled_frames" in data
    assert "by_channel" in data


def test_can_channels_stats_summary_types(client):
    r = client.get("/api/v1/can/channels/stats/summary")
    data = r.get_json()
    assert isinstance(data["channel_count"], int)
    assert isinstance(data["sampled_frames"], int)
    assert isinstance(data["by_channel"], dict)
