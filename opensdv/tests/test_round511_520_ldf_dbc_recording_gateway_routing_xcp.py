"""Rounds 511-520: LDF schedules/stats summaries, DBC stats/signal-counts summaries,
recording session stats and trigger summaries, gateway/routing rules stats summaries,
preset metadata summary, XCP session status summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def dbc_id(client):
    r = client.post("/api/v1/dbc", json={"name": "test511.dbc"})
    if r.status_code not in (200, 201):
        pytest.skip(f"DBC creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def preset_name(client):
    r = client.post("/api/v1/can/presets", json={"name": "p511"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Preset creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("name", "p511")


@pytest.fixture
def gateway_rule_id(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "can0", "dst": "can1"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Gateway rule creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def routing_rule_id(client):
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "can0", "dst_channel": "can1"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Routing rule creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def xcp_session_id(client):
    r = client.post("/api/v1/xcp/sessions",
                    json={"host": "127.0.0.1", "port": 5555})
    if r.status_code not in (200, 201):
        pytest.skip(f"XCP session creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("session_id") or r.get_json().get("id")


@pytest.fixture
def recording_session_id(client):
    r = client.post("/api/v1/can/recording/sessions", json={"name": "rec511"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Recording session creation failed: {r.get_data(as_text=True)}")
    data = r.get_json()
    return data.get("id") or data.get("session_id")


# ── Round 511: LDF schedules condensed summary ────────────────────────────────

def test_ldf_schedules_summary_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_511/schedules/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_ldf_schedules_summary_shape(client):
    r = client.get("/api/v1/lin/ldf")
    if r.status_code != 200:
        pytest.skip("LDF listing unavailable")
    ldfs = r.get_json().get("ldfs", r.get_json().get("ldf_files", []))
    if not ldfs:
        pytest.skip("no LDF files loaded")
    lid = ldfs[0]["id"]
    r2 = client.get(f"/api/v1/lin/ldf/{lid}/schedules/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "schedule_count" in data
    assert isinstance(data["schedule_count"], int)


# ── Round 512: DBC stats condensed summary ────────────────────────────────────

def test_dbc_stats_summary_unknown(client):
    r = client.get("/api/v1/dbc/no_such_512/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_stats_summary_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "message_count" in data
    assert "signal_count" in data


def test_dbc_stats_summary_types(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/stats/summary")
    data = r.get_json()
    assert isinstance(data["message_count"], int)
    assert isinstance(data["signal_count"], int)


# ── Round 513: Recording session stats condensed summary ──────────────────────

def test_recording_session_stats_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_513/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_stats_summary_shape(client, recording_session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{recording_session_id}/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "frame_count" in data
    assert "signal_count" in data
    assert isinstance(data["frame_count"], int)
    assert isinstance(data["signal_count"], int)


# ── Round 514: Gateway rules aggregate stats condensed summary ────────────────

def test_gateway_rules_stats_summary_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/stats/summary")
    assert r.status_code == 200


def test_gateway_rules_stats_summary_shape(client):
    r = client.get("/api/v1/can/gateway/rules/stats/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled_count" in data
    assert "total_forwarded" in data


def test_gateway_rules_stats_summary_types(client):
    r = client.get("/api/v1/can/gateway/rules/stats/summary")
    data = r.get_json()
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["enabled_count"], int)
    assert isinstance(data["total_forwarded"], int)


def test_gateway_rules_stats_summary_reflects_rule(client, gateway_rule_id):
    r = client.get("/api/v1/can/gateway/rules/stats/summary")
    data = r.get_json()
    assert data["rule_count"] >= 1


# ── Round 515: LDF stats condensed summary ────────────────────────────────────

def test_ldf_stats_summary_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_515/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_ldf_stats_summary_shape(client):
    r = client.get("/api/v1/lin/ldf")
    if r.status_code != 200:
        pytest.skip("LDF listing unavailable")
    ldfs = r.get_json().get("ldfs", r.get_json().get("ldf_files", []))
    if not ldfs:
        pytest.skip("no LDF files loaded")
    lid = ldfs[0]["id"]
    r2 = client.get(f"/api/v1/lin/ldf/{lid}/stats/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "signal_count" in data
    assert "frame_count" in data
    assert "schedule_count" in data


# ── Round 516: Preset metadata condensed summary ──────────────────────────────

def test_preset_metadata_summary_unknown(client):
    r = client.get("/api/v1/can/presets/no_such_516/metadata/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_preset_metadata_summary_shape(client, preset_name):
    r = client.get(f"/api/v1/can/presets/{preset_name}/metadata/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "node_count" in data
    assert "has_timestamp" in data
    assert isinstance(data["node_count"], int)
    assert isinstance(data["has_timestamp"], bool)


# ── Round 517: XCP session status condensed summary ──────────────────────────

def test_xcp_session_status_summary_unknown(client):
    r = client.get("/api/v1/xcp/sessions/no_such_517/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_xcp_session_status_summary_shape(client, xcp_session_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_session_id}/status/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "connected" in data
    assert "host" in data
    assert "port" in data
    assert isinstance(data["connected"], bool)


# ── Round 518: Routing rules aggregate stats condensed summary ────────────────

def test_routing_rules_stats_summary_returns_200(client):
    r = client.get("/api/v1/can/routing/rules/stats/summary")
    assert r.status_code == 200


def test_routing_rules_stats_summary_shape(client):
    r = client.get("/api/v1/can/routing/rules/stats/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled_count" in data
    assert "total_forwarded" in data


def test_routing_rules_stats_summary_reflects_rule(client, routing_rule_id):
    r = client.get("/api/v1/can/routing/rules/stats/summary")
    data = r.get_json()
    assert data["rule_count"] >= 1


# ── Round 519: Recording trigger condensed summary ────────────────────────────

def test_recording_trigger_summary_returns_200(client):
    r = client.get("/api/v1/can/recording/trigger/summary")
    assert r.status_code == 200


def test_recording_trigger_summary_shape(client):
    r = client.get("/api/v1/can/recording/trigger/summary")
    data = r.get_json()
    assert "has_start" in data
    assert "has_stop" in data
    assert "active" in data
    assert isinstance(data["has_start"], bool)
    assert isinstance(data["has_stop"], bool)
    assert isinstance(data["active"], bool)


# ── Round 520: DBC signal counts condensed summary ───────────────────────────

def test_dbc_signal_counts_summary_unknown(client):
    r = client.get("/api/v1/dbc/no_such_520/signal-counts/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_signal_counts_summary_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/signal-counts/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "message_count" in data
    assert "total_signals" in data
    assert isinstance(data["message_count"], int)
    assert isinstance(data["total_signals"], int)
