"""Rounds 161-165: Reporting — health, signal coverage, test summary, audit CSV, metrics."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 161: system health report ──────────────────────────────────────────

def test_health_report_returns_200(client):
    r = client.get("/api/v1/can/report/health")
    assert r.status_code == 200


def test_health_report_has_required_keys(client):
    r = client.get("/api/v1/can/report/health")
    data = r.get_json()
    for key in ("channels", "signals", "recording", "alerts"):
        assert key in data, f"missing key: {key}"


def test_health_report_signals_shape(client):
    r = client.get("/api/v1/can/report/health")
    data = r.get_json()
    assert "known" in data["signals"]
    assert "forced" in data["signals"]


def test_health_report_recording_shape(client):
    r = client.get("/api/v1/can/report/health")
    data = r.get_json()
    assert "active" in data["recording"]
    assert isinstance(data["recording"]["active"], bool)


# ── Round 162: signal coverage report ────────────────────────────────────────

def test_coverage_empty_expected(client):
    r = client.post("/api/v1/can/report/signal-coverage", json={"expected": []})
    assert r.status_code == 200
    assert r.get_json()["coverage_pct"] == 100.0


def test_coverage_invalid_expected(client):
    r = client.post("/api/v1/can/report/signal-coverage",
                    json={"expected": "not-a-list"})
    assert r.status_code == 400


def test_coverage_all_missing(client):
    r = client.post("/api/v1/can/report/signal-coverage",
                    json={"expected": ["NeverSeenSignal161a", "NeverSeenSignal161b"]})
    assert r.status_code == 200
    data = r.get_json()
    assert data["coverage_pct"] == 0.0
    assert len(data["missing"]) == 2


def test_coverage_partial_hit(client):
    from opensdv.runtime import signals as sig_store
    import time
    with sig_store._lock:
        sig_store.latest["CovSeen161"] = {"value": 1.0, "unit": "", "time": time.time()}
    r = client.post("/api/v1/can/report/signal-coverage",
                    json={"expected": ["CovSeen161", "CovMissing161"]})
    data = r.get_json()
    assert "CovSeen161" in data["seen"]
    assert "CovMissing161" in data["missing"]
    assert 0 < data["coverage_pct"] < 100


# ── Round 163: test summary report ───────────────────────────────────────────

def test_summary_returns_200(client):
    r = client.get("/api/v1/can/report/test-summary")
    assert r.status_code == 200


def test_summary_shape(client):
    r = client.get("/api/v1/can/report/test-summary")
    data = r.get_json()
    for key in ("total_jobs", "passed", "failed", "running"):
        assert key in data, f"missing key: {key}"


def test_summary_counts_non_negative(client):
    r = client.get("/api/v1/can/report/test-summary")
    data = r.get_json()
    assert data["total_jobs"] >= 0
    assert data["passed"] >= 0
    assert data["failed"] >= 0


# ── Round 164: audit CSV export ───────────────────────────────────────────────

def test_audit_csv_returns_200(client):
    r = client.get("/api/v1/audit/export.csv")
    assert r.status_code == 200


def test_audit_csv_content_type(client):
    r = client.get("/api/v1/audit/export.csv")
    assert "text/csv" in r.content_type


def test_audit_csv_has_header(client):
    r = client.get("/api/v1/audit/export.csv")
    text = r.data.decode()
    assert "action" in text
    assert "time" in text


def test_audit_csv_limit_param(client):
    r = client.get("/api/v1/audit/export.csv?limit=10")
    assert r.status_code == 200


# ── Round 165: metrics report ─────────────────────────────────────────────────

def test_metrics_returns_200(client):
    r = client.get("/api/v1/can/report/metrics")
    assert r.status_code == 200


def test_metrics_shape(client):
    r = client.get("/api/v1/can/report/metrics")
    data = r.get_json()
    for key in ("channels", "signals", "alerts", "jobs", "recording"):
        assert key in data, f"missing key: {key}"


def test_metrics_signals_shape(client):
    r = client.get("/api/v1/can/report/metrics")
    data = r.get_json()
    assert "total" in data["signals"]
    assert isinstance(data["signals"]["total"], int)


def test_metrics_jobs_shape(client):
    r = client.get("/api/v1/can/report/metrics")
    data = r.get_json()
    assert "total" in data["jobs"]
    assert "running" in data["jobs"]
