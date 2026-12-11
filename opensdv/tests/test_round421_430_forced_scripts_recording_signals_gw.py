"""Rounds 421-430: forced overrides, script runs, recording events, signal stats,
gateway summary, webhook deliveries, active faults, trace recent, stimuli, scheduler tasks."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def script_id(client):
    r = client.post("/api/v1/scripts",
                    json={"name": "test_script_421", "source": "print('hello')",
                          "language": "python"})
    if r.status_code != 201:
        pytest.skip(f"script creation failed: {r.get_data(as_text=True)}")
    return r.get_json()["id"]


@pytest.fixture
def rec_session_id(client):
    r = client.post("/api/v1/can/recording/sessions", json={"name": "test_423"})
    if r.status_code != 201:
        pytest.skip(f"recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json()["id"]


@pytest.fixture
def webhook_id(client):
    r = client.post("/api/v1/can/webhooks",
                    json={"url": "http://localhost:19999/webhook",
                          "events": ["alert"]})
    if r.status_code != 201:
        pytest.skip(f"webhook creation failed: {r.get_data(as_text=True)}")
    data = r.get_json()
    return data.get("id") or data.get("webhook", {}).get("id")


# ── Round 421: Forced signal overrides summary ────────────────────────────────

def test_signals_forced_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/forced/summary")
    assert r.status_code == 200


def test_signals_forced_summary_shape(client):
    r = client.get("/api/v1/can/signals/forced/summary")
    data = r.get_json()
    assert "override_count" in data
    assert "by_source" in data


def test_signals_forced_summary_types(client):
    r = client.get("/api/v1/can/signals/forced/summary")
    data = r.get_json()
    assert isinstance(data["override_count"], int)
    assert isinstance(data["by_source"], dict)


# ── Round 422: Script runs summary ───────────────────────────────────────────

def test_script_runs_summary_unknown(client):
    r = client.get("/api/v1/scripts/no_such_422/runs/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_script_runs_summary_shape(client, script_id):
    r = client.get(f"/api/v1/scripts/{script_id}/runs/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "script_id" in data
    assert "run_count" in data
    assert "by_status" in data


def test_script_runs_summary_types(client, script_id):
    r = client.get(f"/api/v1/scripts/{script_id}/runs/summary")
    data = r.get_json()
    assert isinstance(data["run_count"], int)
    assert isinstance(data["by_status"], dict)


# ── Round 423: Recording session events summary ───────────────────────────────

def test_recording_session_events_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_423/events/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_events_summary_shape(client, rec_session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{rec_session_id}/events/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "event_count" in data
    assert "by_type" in data


# ── Round 424: Single signal stats summary ───────────────────────────────────

def test_signal_stats_summary_no_data(client):
    r = client.get("/api/v1/can/signals/NonExistentSignal_424/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert data["count"] == 0
    assert data["min"] is None


def test_signal_stats_summary_shape(client):
    r = client.get("/api/v1/can/signals/Speed/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "count" in data


# ── Round 425: Gateway rules summary ─────────────────────────────────────────

def test_gateway_summary_returns_200(client):
    r = client.get("/api/v1/can/gateway/summary")
    assert r.status_code == 200


def test_gateway_summary_shape(client):
    r = client.get("/api/v1/can/gateway/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled" in data
    assert "disabled" in data


def test_gateway_summary_types(client):
    r = client.get("/api/v1/can/gateway/summary")
    data = r.get_json()
    assert isinstance(data["rule_count"], int)
    assert data["enabled"] + data["disabled"] == data["rule_count"]


# ── Round 426: Webhook deliveries summary ────────────────────────────────────

def test_webhook_deliveries_summary_unknown(client):
    r = client.get("/api/v1/can/webhooks/no_such_426/deliveries/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_webhook_deliveries_summary_shape(client, webhook_id):
    r = client.get(f"/api/v1/can/webhooks/{webhook_id}/deliveries/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "hook_id" in data
    assert "delivery_count" in data
    assert "by_status" in data


# ── Round 427: Active faults summary ─────────────────────────────────────────

def test_faults_active_summary_returns_200(client):
    r = client.get("/api/v1/can/faults/active/summary")
    assert r.status_code == 200


def test_faults_active_summary_shape(client):
    r = client.get("/api/v1/can/faults/active/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "by_action" in data


def test_faults_active_summary_types(client):
    r = client.get("/api/v1/can/faults/active/summary")
    data = r.get_json()
    assert isinstance(data["active_count"], int)
    assert isinstance(data["by_action"], dict)


# ── Round 428: Trace recent frames ───────────────────────────────────────────

def test_can_trace_recent_returns_200(client):
    r = client.get("/api/v1/can/trace/recent")
    assert r.status_code == 200


def test_can_trace_recent_shape(client):
    r = client.get("/api/v1/can/trace/recent")
    data = r.get_json()
    assert "frames" in data
    assert "count" in data


def test_can_trace_recent_limit(client):
    r = client.get("/api/v1/can/trace/recent?limit=10")
    data = r.get_json()
    assert data["count"] <= 10


def test_can_trace_recent_invalid_limit(client):
    r = client.get("/api/v1/can/trace/recent?limit=abc")
    assert r.status_code == 400


# ── Round 429: Stimuli summary ────────────────────────────────────────────────

def test_stimuli_summary_returns_200(client):
    r = client.get("/api/v1/can/stimuli/summary")
    assert r.status_code == 200


def test_stimuli_summary_shape(client):
    r = client.get("/api/v1/can/stimuli/summary")
    data = r.get_json()
    assert "stimulus_count" in data
    assert "running" in data
    assert "stopped" in data


def test_stimuli_summary_types(client):
    r = client.get("/api/v1/can/stimuli/summary")
    data = r.get_json()
    assert isinstance(data["stimulus_count"], int)
    assert data["running"] + data["stopped"] == data["stimulus_count"]


# ── Round 430: Scheduler tasks summary ───────────────────────────────────────

def test_scheduler_tasks_summary_returns_200(client):
    r = client.get("/api/v1/can/scheduler/tasks/summary")
    assert r.status_code == 200


def test_scheduler_tasks_summary_shape(client):
    r = client.get("/api/v1/can/scheduler/tasks/summary")
    data = r.get_json()
    assert "running" in data
    assert "task_count" in data
    assert "tick_hz" in data
    assert "tick_count" in data


def test_scheduler_tasks_summary_types(client):
    r = client.get("/api/v1/can/scheduler/tasks/summary")
    data = r.get_json()
    assert isinstance(data["task_count"], int)
    assert isinstance(data["tick_count"], int)
