"""Rounds 381-390: DBC get/summary, replay/annotations/recording/stimulus/webhook/signal-replay/routing/gateway summaries."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def dbc_id(client):
    """Upload a minimal DBC and return its id."""
    import io
    dbc_text = b"""VERSION ""\nNS_ :\nBS_:\nBU_:\nBO_ 100 Msg1: 8 Vector__XXX\n SG_ Speed : 0|8@1+ (1,0) [0|255] "km/h" Vector__XXX\n"""
    r = client.post("/api/v1/dbc",
                    data={"file": (io.BytesIO(dbc_text), "test_381.dbc")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def routing_rule_id(client):
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "vcan0", "dst_channel": "vcan1", "signals": ["Speed"]})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def gateway_rule_id(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "vcan0", "dst": "vcan1", "can_id": 0x100})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 381: DBC file get ────────────────────────────────────────────────────

def test_dbc_get_unknown(client):
    r = client.get("/api/v1/dbc/no_such_dbc")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_get_returns_200(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}")
    assert r.status_code == 200


def test_dbc_get_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}")
    data = r.get_json()
    assert "id" in data
    assert "filename" in data
    assert "message_count" in data
    assert "signal_count" in data


# ── Round 382: DBC file summary ────────────────────────────────────────────────

def test_dbc_one_summary_unknown(client):
    r = client.get("/api/v1/dbc/no_such_dbc/summary")
    assert r.status_code == 404


def test_dbc_one_summary_returns_200(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/summary")
    assert r.status_code == 200


def test_dbc_one_summary_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "filename" in data
    assert "message_count" in data
    assert "signal_count" in data
    assert "by_sender" in data


# ── Round 383: CAN replay session summary ─────────────────────────────────────

def test_can_replay_summary_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_session/summary")
    assert r.status_code == 404


# ── Round 384: Signal annotations summary ─────────────────────────────────────

def test_signal_annotations_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/annotations/summary")
    assert r.status_code == 200


def test_signal_annotations_summary_shape(client):
    r = client.get("/api/v1/can/signals/annotations/summary")
    data = r.get_json()
    assert "annotation_count" in data
    assert "annotated_signals" in data


def test_signal_annotations_summary_types(client):
    r = client.get("/api/v1/can/signals/annotations/summary")
    data = r.get_json()
    assert isinstance(data["annotation_count"], int)
    assert isinstance(data["annotated_signals"], int)


# ── Round 385: Recording session signals ──────────────────────────────────────

def test_recording_session_signals_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such/signals")
    assert r.status_code == 404


def test_recording_session_signals_shape(client):
    r = client.post("/api/v1/can/recording/sessions", json={"name": "test_381"})
    if r.status_code == 201:
        sid = r.get_json()["id"]
        r2 = client.get(f"/api/v1/can/recording/sessions/{sid}/signals")
        assert r2.status_code == 200
        data = r2.get_json()
        assert "session_id" in data
        assert "signals" in data
        assert "count" in data


# ── Round 386: Stimulus job summary ───────────────────────────────────────────

def test_stimulus_job_summary_unknown(client):
    r = client.get("/api/v1/can/stimulus/no_such_job/summary")
    assert r.status_code == 404


# ── Round 387: Webhook summary ────────────────────────────────────────────────

def test_webhook_summary_unknown(client):
    r = client.get("/api/v1/can/webhooks/no_such_hook/summary")
    assert r.status_code == 404


def test_webhook_summary_shape(client):
    r = client.post("/api/v1/can/webhooks",
                    json={"url": "http://localhost:9999/hook", "events": ["signal"]})
    if r.status_code == 201:
        hook_id = r.get_json()["webhook"]["id"]
        r2 = client.get(f"/api/v1/can/webhooks/{hook_id}/summary")
        assert r2.status_code == 200
        data = r2.get_json()
        assert "id" in data
        assert "url" in data
        assert "delivery_count" in data


# ── Round 388: Signal replay summary ─────────────────────────────────────────

def test_signal_replay_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/replay/summary")
    assert r.status_code == 200


def test_signal_replay_summary_shape(client):
    r = client.get("/api/v1/can/signals/replay/summary")
    data = r.get_json()
    assert "state" in data
    assert "total" in data
    assert "sent" in data
    assert "speed" in data
    assert "progress_pct" in data


def test_signal_replay_summary_idle(client):
    r = client.get("/api/v1/can/signals/replay/summary")
    assert r.get_json()["state"] == "idle"


# ── Round 389: Routing rule summary ──────────────────────────────────────────

def test_routing_rule_summary_unknown(client):
    r = client.get("/api/v1/can/routing/rules/no_such/summary")
    assert r.status_code == 404


def test_routing_rule_summary_returns_200(client, routing_rule_id):
    r = client.get(f"/api/v1/can/routing/rules/{routing_rule_id}/summary")
    assert r.status_code == 200


def test_routing_rule_summary_shape(client, routing_rule_id):
    r = client.get(f"/api/v1/can/routing/rules/{routing_rule_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "src_channel" in data
    assert "dst_channel" in data
    assert "enabled" in data
    assert "signal_count" in data


# ── Round 390: Gateway rule summary ──────────────────────────────────────────

def test_gateway_rule_summary_unknown(client):
    r = client.get("/api/v1/can/gateway/rules/no_such/summary")
    assert r.status_code == 404


def test_gateway_rule_summary_returns_200(client, gateway_rule_id):
    r = client.get(f"/api/v1/can/gateway/rules/{gateway_rule_id}/summary")
    assert r.status_code == 200


def test_gateway_rule_summary_shape(client, gateway_rule_id):
    r = client.get(f"/api/v1/can/gateway/rules/{gateway_rule_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "src" in data
    assert "dst" in data
    assert "enabled" in data
