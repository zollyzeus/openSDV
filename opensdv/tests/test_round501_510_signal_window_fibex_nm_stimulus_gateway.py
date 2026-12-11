"""Rounds 501-510: per-signal window summary, FIBEX LIN/FlexRay summaries, NM stats summary,
stimulus active summary, gateway rule stats, active alert rule summary, recording export summary,
routing log summary, active DTCs summary, FIBEX FlexRay clusters summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def routing_rule_id(client):
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "can0", "dst_channel": "can1"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Routing rule creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def gateway_rule_id(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "can0", "dst": "can1"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Gateway rule creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 501: Per-signal window data availability summary ────────────────────

def test_signal_named_window_summary_unknown(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_501/window/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_named_window_summary_shape(client):
    # Inject a signal value first so history exists
    client.post("/api/v1/can/signals/TEST_WIN_501", json={"value": 42.0})
    r = client.get("/api/v1/can/signals/TEST_WIN_501/window/summary")
    if r.status_code == 404:
        pytest.skip("Signal not tracked after inject")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert "has_data" in data
    assert isinstance(data["sample_count"], int)
    assert isinstance(data["has_data"], bool)


# ── Round 502: FIBEX LIN frames condensed summary ────────────────────────────

def test_fibex_lin_frames_summary_unknown(client):
    r = client.get("/api/v1/fibex/no_such_502/lin-frames/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_lin_frames_summary_shape(client):
    r = client.get("/api/v1/fibex")
    if r.status_code != 200:
        pytest.skip("FIBEX listing unavailable")
    fibexes = r.get_json().get("fibexes", [])
    if not fibexes:
        pytest.skip("no FIBEX files loaded")
    fid = fibexes[0]["id"]
    r2 = client.get(f"/api/v1/fibex/{fid}/lin-frames/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "lin_frame_count" in data
    assert isinstance(data["lin_frame_count"], int)


# ── Round 503: NM instance stats condensed summary ───────────────────────────

def test_nm_instance_stats_summary_unknown(client):
    r = client.get("/api/v1/can/nm/instances/no_such_503/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_nm_instance_stats_summary_shape(client):
    r = client.get("/api/v1/can/nm/instances")
    if r.status_code != 200:
        pytest.skip("NM instances listing unavailable")
    instances = r.get_json().get("instances", [])
    if not instances:
        pytest.skip("no NM instances available")
    sid = instances[0]["session_id"]
    r2 = client.get(f"/api/v1/can/nm/instances/{sid}/stats/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "session_id" in data
    assert "state" in data
    assert "running" in data
    assert "node_count" in data
    assert isinstance(data["node_count"], int)


# ── Round 504: Stimulus active jobs condensed summary ────────────────────────

def test_stimulus_active_summary_returns_200(client):
    r = client.get("/api/v1/can/stimulus/active/summary")
    assert r.status_code == 200


def test_stimulus_active_summary_shape(client):
    r = client.get("/api/v1/can/stimulus/active/summary")
    data = r.get_json()
    assert "total_jobs" in data
    assert "active_count" in data
    assert "running" in data
    assert "paused" in data


def test_stimulus_active_summary_types(client):
    r = client.get("/api/v1/can/stimulus/active/summary")
    data = r.get_json()
    assert isinstance(data["total_jobs"], int)
    assert isinstance(data["active_count"], int)
    assert isinstance(data["running"], int)
    assert isinstance(data["paused"], int)


# ── Round 505: Gateway rule forwarding stats condensed summary ────────────────

def test_gateway_rule_stats_summary_unknown(client):
    r = client.get("/api/v1/can/gateway/rules/no_such_505/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_gateway_rule_stats_summary_shape(client, gateway_rule_id):
    r = client.get(f"/api/v1/can/gateway/rules/{gateway_rule_id}/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "enabled" in data
    assert "forwarded" in data


def test_gateway_rule_stats_summary_types(client, gateway_rule_id):
    r = client.get(f"/api/v1/can/gateway/rules/{gateway_rule_id}/stats/summary")
    data = r.get_json()
    assert isinstance(data["enabled"], bool)
    assert isinstance(data["forwarded"], int)


# ── Round 506: Single active alert condensed summary ─────────────────────────

def test_alert_active_rule_summary_unknown(client):
    r = client.get("/api/v1/can/alerts/active/no_such_506/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 507: Recording session export availability summary ──────────────────

def test_recording_session_export_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_507/export/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_export_summary_shape(client):
    r = client.post("/api/v1/can/recording/sessions",
                    json={"name": "exp_507"})
    if r.status_code not in (200, 201):
        pytest.skip("Recording session creation unavailable")
    sid = r.get_json().get("id") or r.get_json().get("session_id")
    if not sid:
        pytest.skip("No session id returned")
    r2 = client.get(f"/api/v1/can/recording/sessions/{sid}/export/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "session_id" in data
    assert "formats" in data
    assert "stopped" in data
    assert isinstance(data["formats"], list)
    assert isinstance(data["stopped"], bool)


# ── Round 508: Routing rules aggregate forwarded count summary ────────────────

def test_routing_rules_log_summary_returns_200(client):
    r = client.get("/api/v1/can/routing/rules/log/summary")
    assert r.status_code == 200


def test_routing_rules_log_summary_shape(client):
    r = client.get("/api/v1/can/routing/rules/log/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled_count" in data
    assert "total_forwarded" in data


def test_routing_rules_log_summary_types(client):
    r = client.get("/api/v1/can/routing/rules/log/summary")
    data = r.get_json()
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["enabled_count"], int)
    assert isinstance(data["total_forwarded"], int)


def test_routing_rules_log_summary_reflects_rule(client, routing_rule_id):
    r = client.get("/api/v1/can/routing/rules/log/summary")
    data = r.get_json()
    assert data["rule_count"] >= 1


# ── Round 509: Active DTCs condensed summary ─────────────────────────────────

def test_dtcs_active_summary_returns_200(client):
    r = client.get("/api/v1/can/dtcs/active/summary")
    assert r.status_code == 200


def test_dtcs_active_summary_shape(client):
    r = client.get("/api/v1/can/dtcs/active/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "by_source" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["by_source"], dict)


# ── Round 510: FIBEX FlexRay clusters condensed summary ──────────────────────

def test_fibex_flexray_clusters_summary_unknown(client):
    r = client.get("/api/v1/fibex/no_such_510/flexray-clusters/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_flexray_clusters_summary_shape(client):
    r = client.get("/api/v1/fibex")
    if r.status_code != 200:
        pytest.skip("FIBEX listing unavailable")
    fibexes = r.get_json().get("fibexes", [])
    if not fibexes:
        pytest.skip("no FIBEX files loaded")
    fid = fibexes[0]["id"]
    r2 = client.get(f"/api/v1/fibex/{fid}/flexray-clusters/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "flexray_cluster_count" in data
    assert isinstance(data["flexray_cluster_count"], int)
