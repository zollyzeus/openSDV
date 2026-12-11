"""Rounds 391-400: jobs get/summary, DTC summaries, alert rule/history summaries, faults/log."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def alert_rule_id(client):
    """Create an alert rule and return its id."""
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "Speed", "min": 0, "max": 200,
                          "severity": "warning", "message": "Speed too high"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def routing_rule_id(client):
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "vcan0", "dst_channel": "vcan1", "signals": ["Speed"]})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 391: Job get by id ──────────────────────────────────────────────────

def test_job_get_unknown(client):
    r = client.get("/api/v1/jobs/no_such_job")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 392: DTC code condensed summary ─────────────────────────────────────

def test_dtc_code_summary_unknown(client):
    r = client.get("/api/v1/can/dtcs/NO_SUCH_CODE/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dtc_code_summary_shape(client):
    """Inject a DTC then retrieve its summary."""
    client.post("/api/v1/can/dtcs", json={"code_hex": "0xA001", "source": "test_391"})
    r = client.get("/api/v1/can/dtcs/0xA001/summary")
    if r.status_code == 200:
        data = r.get_json()
        assert "code_hex" in data
        assert "snapshot_count" in data
        assert "source" in data


# ── Round 393: Alert rule condensed summary ───────────────────────────────────

def test_alert_rule_summary_unknown(client):
    r = client.get("/api/v1/can/alerts/rules/no_such/summary")
    assert r.status_code == 404


def test_alert_rule_summary_returns_200(client, alert_rule_id):
    r = client.get(f"/api/v1/can/alerts/rules/{alert_rule_id}/summary")
    assert r.status_code == 200


def test_alert_rule_summary_shape(client, alert_rule_id):
    r = client.get(f"/api/v1/can/alerts/rules/{alert_rule_id}/summary")
    data = r.get_json()
    assert "id" in data
    assert "signal" in data
    assert "enabled" in data
    assert "active_count" in data


# ── Round 394: Alert history aggregate summary ────────────────────────────────

def test_alert_history_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/history/summary")
    assert r.status_code == 200


def test_alert_history_summary_shape(client):
    r = client.get("/api/v1/can/alerts/history/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_signal" in data
    assert "by_severity" in data


def test_alert_history_summary_types(client):
    r = client.get("/api/v1/can/alerts/history/summary")
    data = r.get_json()
    assert isinstance(data["total"], int)
    assert isinstance(data["by_signal"], dict)
    assert isinstance(data["by_severity"], dict)


# ── Round 395: Scheduled fault injections ─────────────────────────────────────

def test_faults_scheduled_returns_200(client):
    r = client.get("/api/v1/can/faults/scheduled")
    assert r.status_code == 200


def test_faults_scheduled_shape(client):
    r = client.get("/api/v1/can/faults/scheduled")
    data = r.get_json()
    assert "scheduled" in data
    assert "count" in data


def test_faults_scheduled_count_matches(client):
    r = client.get("/api/v1/can/faults/scheduled")
    data = r.get_json()
    assert data["count"] == len(data["scheduled"])


# ── Round 396: Recent log entries ────────────────────────────────────────────

def test_can_log_recent_returns_200(client):
    r = client.get("/api/v1/can/log/recent")
    assert r.status_code == 200


def test_can_log_recent_shape(client):
    r = client.get("/api/v1/can/log/recent")
    data = r.get_json()
    assert "entries" in data
    assert "count" in data


def test_can_log_recent_limit(client):
    r = client.get("/api/v1/can/log/recent?limit=5")
    data = r.get_json()
    assert data["count"] <= 5


def test_can_log_recent_invalid_limit(client):
    r = client.get("/api/v1/can/log/recent?limit=abc")
    assert r.status_code == 400


# ── Round 397: CAN log JSON export ───────────────────────────────────────────

def test_can_log_export_json_returns_200(client):
    r = client.get("/api/v1/can/log/export.json")
    assert r.status_code == 200


def test_can_log_export_json_content_type(client):
    r = client.get("/api/v1/can/log/export.json")
    assert "application/json" in r.content_type


def test_can_log_export_json_is_list(client):
    import json
    r = client.get("/api/v1/can/log/export.json")
    data = json.loads(r.data)
    assert isinstance(data, list)


# ── Round 398: Job condensed summary ─────────────────────────────────────────

def test_job_summary_unknown(client):
    r = client.get("/api/v1/jobs/no_such_job/summary")
    assert r.status_code == 404


# ── Round 399: DTC code snapshots summary ────────────────────────────────────

def test_dtc_snapshots_summary_unknown(client):
    r = client.get("/api/v1/can/dtcs/NO_SUCH/snapshots/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dtc_snapshots_summary_shape(client):
    client.post("/api/v1/can/dtcs", json={"code_hex": "0xB002", "source": "test_399"})
    r = client.get("/api/v1/can/dtcs/0xB002/snapshots/summary")
    if r.status_code == 200:
        data = r.get_json()
        assert "code_hex" in data
        assert "snapshot_count" in data


# ── Round 400: DTC history aggregate summary ─────────────────────────────────

def test_dtc_history_summary_returns_200(client):
    r = client.get("/api/v1/can/dtcs/history/summary")
    assert r.status_code == 200


def test_dtc_history_summary_shape(client):
    r = client.get("/api/v1/can/dtcs/history/summary")
    data = r.get_json()
    assert "total" in data
    assert "unique_codes" in data
    assert "by_source" in data


def test_dtc_history_summary_types(client):
    r = client.get("/api/v1/can/dtcs/history/summary")
    data = r.get_json()
    assert isinstance(data["total"], int)
    assert isinstance(data["unique_codes"], int)
    assert isinstance(data["by_source"], dict)
