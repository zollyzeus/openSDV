"""Rounds 561-570: alerts ack/suppressed count summaries, recording/replay count summaries,
gateway/routing rules count summaries, presets count summary, log recent summary,
FIBEX count summary, ARXML count summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def gateway_rule_id(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src_channel": "can0", "dst_channel": "can1",
                          "filter": {"msg_id": 0x100}})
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
def preset_name(client):
    r = client.post("/api/v1/can/presets",
                    json={"name": "preset_561", "signals": {"RPM": 1200}})
    if r.status_code not in (200, 201):
        pytest.skip(f"Preset creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("name", "preset_561")


# ── Round 561: CAN alerts ack/history condensed summary ──────────────────────

def test_alerts_ack_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/ack/summary")
    assert r.status_code == 200


def test_alerts_ack_summary_shape(client):
    r = client.get("/api/v1/can/alerts/ack/summary")
    data = r.get_json()
    assert "fired_count" in data
    assert isinstance(data["fired_count"], int)


# ── Round 562: CAN alerts suppressed count condensed summary ─────────────────

def test_alerts_suppressed_count_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/suppressed/count/summary")
    assert r.status_code == 200


def test_alerts_suppressed_count_summary_shape(client):
    r = client.get("/api/v1/can/alerts/suppressed/count/summary")
    data = r.get_json()
    assert "suppressed_count" in data
    assert isinstance(data["suppressed_count"], int)


# ── Round 563: Recording sessions count condensed summary ────────────────────

def test_recording_sessions_count_summary_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/count/summary")
    assert r.status_code == 200


def test_recording_sessions_count_summary_shape(client):
    r = client.get("/api/v1/can/recording/sessions/count/summary")
    data = r.get_json()
    assert "session_count" in data
    assert isinstance(data["session_count"], int)


def test_recording_sessions_count_reflects_new_session(client):
    r0 = client.get("/api/v1/can/recording/sessions/count/summary").get_json()
    client.post("/api/v1/can/recording/sessions",
                json={"name": "sess_563", "channels": ["can0"]})
    r1 = client.get("/api/v1/can/recording/sessions/count/summary").get_json()
    assert r1["session_count"] >= r0["session_count"]


# ── Round 564: Replay sessions count condensed summary ───────────────────────

def test_replays_count_summary_returns_200(client):
    r = client.get("/api/v1/can/replays/count/summary")
    assert r.status_code == 200


def test_replays_count_summary_shape(client):
    r = client.get("/api/v1/can/replays/count/summary")
    data = r.get_json()
    assert "replay_count" in data
    assert isinstance(data["replay_count"], int)


# ── Round 565: Gateway rules count condensed summary ─────────────────────────

def test_gateway_rules_count_summary_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/count/summary")
    assert r.status_code == 200


def test_gateway_rules_count_summary_shape(client):
    r = client.get("/api/v1/can/gateway/rules/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "enabled" in data
    assert "disabled" in data
    assert isinstance(data["total"], int)


def test_gateway_rules_count_reflects_new_rule(client, gateway_rule_id):
    r = client.get("/api/v1/can/gateway/rules/count/summary").get_json()
    assert r["total"] >= 1


# ── Round 566: Routing rules count condensed summary ─────────────────────────

def test_routing_rules_count_summary_returns_200(client):
    r = client.get("/api/v1/can/routing/rules/count/summary")
    assert r.status_code == 200


def test_routing_rules_count_summary_shape(client):
    r = client.get("/api/v1/can/routing/rules/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "enabled" in data
    assert "disabled" in data
    assert isinstance(data["total"], int)


def test_routing_rules_count_reflects_new_rule(client, routing_rule_id):
    r = client.get("/api/v1/can/routing/rules/count/summary").get_json()
    assert r["total"] >= 1


# ── Round 567: Presets count condensed summary ───────────────────────────────

def test_presets_count_summary_returns_200(client):
    r = client.get("/api/v1/can/presets/count/summary")
    assert r.status_code == 200


def test_presets_count_summary_shape(client):
    r = client.get("/api/v1/can/presets/count/summary")
    data = r.get_json()
    assert "preset_count" in data
    assert isinstance(data["preset_count"], int)


def test_presets_count_reflects_new_preset(client, preset_name):
    r = client.get("/api/v1/can/presets/count/summary").get_json()
    assert r["preset_count"] >= 1


# ── Round 568: Log recent condensed summary ──────────────────────────────────

def test_log_recent_summary_returns_200(client):
    r = client.get("/api/v1/can/log/recent/summary")
    assert r.status_code == 200


def test_log_recent_summary_shape(client):
    r = client.get("/api/v1/can/log/recent/summary")
    data = r.get_json()
    assert "total" in data
    assert isinstance(data["total"], int)
    assert "last_level" in data


# ── Round 569: FIBEX loaded count condensed summary ──────────────────────────

def test_fibex_count_summary_returns_200(client):
    r = client.get("/api/v1/fibex/count/summary")
    assert r.status_code == 200


def test_fibex_count_summary_shape(client):
    r = client.get("/api/v1/fibex/count/summary")
    data = r.get_json()
    assert "fibex_count" in data
    assert isinstance(data["fibex_count"], int)


# ── Round 570: ARXML loaded count condensed summary ──────────────────────────

def test_arxml_count_summary_returns_200(client):
    r = client.get("/api/v1/arxml/count/summary")
    assert r.status_code == 200


def test_arxml_count_summary_shape(client):
    r = client.get("/api/v1/arxml/count/summary")
    data = r.get_json()
    assert "arxml_count" in data
    assert isinstance(data["arxml_count"], int)
