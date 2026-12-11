"""Rounds 731-740: audit count, alert stats, DTC history/sources count, scheduled faults,
triggered conditions, edge history, jobs stats/kinds count, config history count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 731: Audit event count condensed summary ───────────────────────────

def test_audit_count_returns_200(client):
    r = client.get("/api/v1/audit/count/summary")
    assert r.status_code == 200


def test_audit_count_shape(client):
    r = client.get("/api/v1/audit/count/summary")
    data = r.get_json()
    assert "event_count" in data
    assert isinstance(data["event_count"], int)
    assert data["event_count"] >= 0


# ── Round 732: Alert stats condensed summary ─────────────────────────────────

def test_alerts_stats_returns_200(client):
    r = client.get("/api/v1/can/alerts/stats/summary")
    assert r.status_code == 200


def test_alerts_stats_shape(client):
    r = client.get("/api/v1/can/alerts/stats/summary")
    data = r.get_json()
    assert "total_rules" in data
    assert "enabled_rules" in data
    assert "currently_active" in data
    assert "total_fired" in data
    assert isinstance(data["total_rules"], int)
    assert isinstance(data["total_fired"], int)


def test_alerts_stats_reflects_add(client):
    r_before = client.get("/api/v1/can/alerts/stats/summary")
    before = r_before.get_json()["total_rules"]
    client.post("/api/v1/can/alerts/rules",
                json={"signal": "ALERT_732", "condition": ">", "threshold": 99.0})
    r_after = client.get("/api/v1/can/alerts/stats/summary")
    assert r_after.get_json()["total_rules"] >= before


# ── Round 733: DTC history count condensed summary ───────────────────────────

def test_dtcs_history_count_returns_200(client):
    r = client.get("/api/v1/can/dtcs/history/count/summary")
    assert r.status_code == 200


def test_dtcs_history_count_shape(client):
    r = client.get("/api/v1/can/dtcs/history/count/summary")
    data = r.get_json()
    assert "history_count" in data
    assert isinstance(data["history_count"], int)
    assert data["history_count"] >= 0


# ── Round 734: DTC sources count condensed summary ───────────────────────────

def test_dtcs_sources_count_returns_200(client):
    r = client.get("/api/v1/can/dtcs/sources/count/summary")
    assert r.status_code == 200


def test_dtcs_sources_count_shape(client):
    r = client.get("/api/v1/can/dtcs/sources/count/summary")
    data = r.get_json()
    assert "source_count" in data
    assert "sources" in data
    assert isinstance(data["source_count"], int)
    assert isinstance(data["sources"], list)
    assert data["source_count"] == len(data["sources"])


# ── Round 735: Scheduled faults count condensed summary ──────────────────────

def test_faults_scheduled_count_returns_200(client):
    r = client.get("/api/v1/can/faults/scheduled/count/summary")
    assert r.status_code == 200


def test_faults_scheduled_count_shape(client):
    r = client.get("/api/v1/can/faults/scheduled/count/summary")
    data = r.get_json()
    assert "scheduled_count" in data
    assert "total_rules" in data
    assert isinstance(data["scheduled_count"], int)
    assert data["scheduled_count"] <= data["total_rules"]


# ── Round 736: Triggered conditions count condensed summary ──────────────────

def test_conditions_triggered_count_returns_200(client):
    r = client.get("/api/v1/can/signals/conditions/triggered/count/summary")
    assert r.status_code == 200


def test_conditions_triggered_count_shape(client):
    r = client.get("/api/v1/can/signals/conditions/triggered/count/summary")
    data = r.get_json()
    assert "triggered_count" in data
    assert "total_conditions" in data
    assert isinstance(data["triggered_count"], int)
    assert data["triggered_count"] <= data["total_conditions"]


# ── Round 737: Edge rule history count condensed summary ─────────────────────

def test_edges_history_count_returns_200(client):
    r = client.get("/api/v1/can/signals/edges/history/count/summary")
    assert r.status_code == 200


def test_edges_history_count_shape(client):
    r = client.get("/api/v1/can/signals/edges/history/count/summary")
    data = r.get_json()
    assert "history_count" in data
    assert "edge_rules" in data
    assert isinstance(data["history_count"], int)
    assert isinstance(data["edge_rules"], int)


# ── Round 738: Jobs aggregate stats condensed summary ────────────────────────

def test_jobs_stats_returns_200(client):
    r = client.get("/api/v1/jobs/stats/summary")
    assert r.status_code == 200


def test_jobs_stats_shape(client):
    r = client.get("/api/v1/jobs/stats/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_status" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["by_status"], dict)


# ── Round 739: Jobs distinct kind count condensed summary ────────────────────

def test_jobs_kinds_count_returns_200(client):
    r = client.get("/api/v1/jobs/kinds/count/summary")
    assert r.status_code == 200


def test_jobs_kinds_count_shape(client):
    r = client.get("/api/v1/jobs/kinds/count/summary")
    data = r.get_json()
    assert "kind_count" in data
    assert isinstance(data["kind_count"], int)
    assert data["kind_count"] >= 0


# ── Round 740: Config history count condensed summary ────────────────────────

def test_config_history_count_returns_200(client):
    r = client.get("/api/v1/can/config/history/count/summary")
    assert r.status_code == 200


def test_config_history_count_shape(client):
    r = client.get("/api/v1/can/config/history/count/summary")
    data = r.get_json()
    assert "history_count" in data
    assert isinstance(data["history_count"], int)
    assert data["history_count"] >= 0
