"""Rounds 931-940: A2L/ODX count, LIN signal count, derived signals list,
channel stats count, routing disabled count, NM topology, recording tags list,
DBC signal names, edge-detector rules count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 931: A2L databases count condensed summary ─────────────────────────

def test_can_a2l_count_returns_200(client):
    r = client.get("/api/v1/can/a2l/count/summary")
    assert r.status_code == 200


def test_can_a2l_count_shape(client):
    r = client.get("/api/v1/can/a2l/count/summary")
    data = r.get_json()
    assert "a2l_count" in data
    assert isinstance(data["a2l_count"], int)
    assert data["a2l_count"] >= 0


# ── Round 932: ODX databases count condensed summary ─────────────────────────

def test_can_odx_count_returns_200(client):
    r = client.get("/api/v1/can/odx/count/summary")
    assert r.status_code == 200


def test_can_odx_count_shape(client):
    r = client.get("/api/v1/can/odx/count/summary")
    data = r.get_json()
    assert "odx_count" in data
    assert isinstance(data["odx_count"], int)
    assert data["odx_count"] >= 0


# ── Round 933: LIN aggregate signal count condensed summary ──────────────────

def test_can_lin_signals_count_returns_200(client):
    r = client.get("/api/v1/can/lin/signals/count/summary")
    assert r.status_code == 200


def test_can_lin_signals_count_shape(client):
    r = client.get("/api/v1/can/lin/signals/count/summary")
    data = r.get_json()
    assert "ldf_count" in data
    assert "total_signals" in data
    assert isinstance(data["ldf_count"], int)
    assert isinstance(data["total_signals"], int)


# ── Round 934: Derived signals detailed list condensed summary ────────────────

def test_can_signals_derived_list_returns_200(client):
    r = client.get("/api/v1/can/signals/derived/list/summary")
    assert r.status_code == 200


def test_can_signals_derived_list_shape(client):
    r = client.get("/api/v1/can/signals/derived/list/summary")
    data = r.get_json()
    assert "derived_count" in data
    assert "derived" in data
    assert isinstance(data["derived_count"], int)
    assert isinstance(data["derived"], list)


# ── Round 935: Channel stats count condensed summary ─────────────────────────

def test_channels_stats_count_returns_200(client):
    r = client.get("/api/v1/can/channels/stats/count/summary")
    assert r.status_code == 200


def test_channels_stats_count_shape(client):
    r = client.get("/api/v1/can/channels/stats/count/summary")
    data = r.get_json()
    assert "stats_channel_count" in data
    assert isinstance(data["stats_channel_count"], int)
    assert data["stats_channel_count"] >= 0


# ── Round 936: Routing rules disabled count condensed summary ─────────────────

def test_routing_rules_disabled_count_returns_200(client):
    r = client.get("/api/v1/can/routing/rules/disabled/count/summary")
    assert r.status_code == 200


def test_routing_rules_disabled_count_shape(client):
    r = client.get("/api/v1/can/routing/rules/disabled/count/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "disabled_count" in data
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["disabled_count"], int)


# ── Round 937: NM topology condensed summary ─────────────────────────────────

def test_nm_topology_returns_200(client):
    r = client.get("/api/v1/can/nm/topology/summary")
    assert r.status_code == 200


def test_nm_topology_shape(client):
    r = client.get("/api/v1/can/nm/topology/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "node_count" in data
    assert isinstance(data["session_count"], int)
    assert isinstance(data["node_count"], int)


# ── Round 938: Recording sessions tags list condensed summary ─────────────────

def test_recording_sessions_tags_list_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/tags/list/summary")
    assert r.status_code == 200


def test_recording_sessions_tags_list_shape(client):
    r = client.get("/api/v1/can/recording/sessions/tags/list/summary")
    data = r.get_json()
    assert "tag_count" in data
    assert "tags" in data
    assert isinstance(data["tag_count"], int)
    assert isinstance(data["tags"], list)


# ── Round 939: DBC signal names condensed summary ────────────────────────────

def test_can_dbc_signals_names_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_939/signals/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 940: Edge detector rules count condensed summary ────────────────────

def test_edge_detector_rules_count_returns_200(client):
    r = client.get("/api/v1/can/edge-detector/rules/count/summary")
    assert r.status_code == 200


def test_edge_detector_rules_count_shape(client):
    r = client.get("/api/v1/can/edge-detector/rules/count/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert isinstance(data["rule_count"], int)
    assert data["rule_count"] >= 0
