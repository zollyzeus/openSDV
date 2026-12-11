"""Rounds 791-800: job finished, LIN ldf nodes/slaves count, SIL-Kit participants,
fault history count, log filter count, colour-rules count, alert rule stats, eventscript run, active jobs."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 791: Job finished status condensed summary ─────────────────────────

def test_job_finished_unknown(client):
    r = client.get("/api/v1/jobs/no_such_791/finished/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_job_finished_shape(client):
    from opensdv.runtime import jobs
    job_list = jobs.list()
    if not job_list:
        pytest.skip("no jobs in test env")
    job_id = job_list[0].id
    r = client.get(f"/api/v1/jobs/{job_id}/finished/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "job_id" in data
    assert "status" in data
    assert "finished_at" in data
    assert "elapsed_s" in data


# ── Round 792: LIN LDF nodes count condensed summary ─────────────────────────

def test_lin_ldf_nodes_count_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_792/nodes/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 793: LIN slaves count condensed summary ────────────────────────────

def test_lin_slaves_count_returns_200(client):
    r = client.get("/api/v1/lin/slaves/count/summary")
    assert r.status_code == 200


def test_lin_slaves_count_shape(client):
    r = client.get("/api/v1/lin/slaves/count/summary")
    data = r.get_json()
    assert "slave_count" in data
    assert "active" in data
    assert isinstance(data["slave_count"], int)
    assert data["slave_count"] in (0, 1)


# ── Round 794: SIL-Kit participants count condensed summary ───────────────────

def test_silkit_participants_count_returns_200(client):
    r = client.get("/api/v1/silkit/participants/count/summary")
    assert r.status_code == 200


def test_silkit_participants_count_shape(client):
    r = client.get("/api/v1/silkit/participants/count/summary")
    data = r.get_json()
    assert "participant_count" in data
    assert isinstance(data["participant_count"], int)
    assert data["participant_count"] >= 0


# ── Round 795: Fault history event count condensed summary ───────────────────

def test_faults_history_count_returns_200(client):
    r = client.get("/api/v1/can/faults/history/count/summary")
    assert r.status_code == 200


def test_faults_history_count_shape(client):
    r = client.get("/api/v1/can/faults/history/count/summary")
    data = r.get_json()
    assert "event_count" in data
    assert isinstance(data["event_count"], int)
    assert data["event_count"] >= 0


# ── Round 796: Log filter count condensed summary ────────────────────────────

def test_log_filter_count_returns_200(client):
    r = client.get("/api/v1/can/log/filter/count/summary")
    assert r.status_code == 200


def test_log_filter_count_shape(client):
    r = client.get("/api/v1/can/log/filter/count/summary")
    data = r.get_json()
    assert "filter_count" in data
    assert "active" in data
    assert isinstance(data["filter_count"], int)
    assert data["filter_count"] in (0, 1, 2)


# ── Round 797: Colour-rules count condensed summary ──────────────────────────

def test_colour_rules_count_returns_200(client):
    r = client.get("/api/v1/can/colour-rules/count/summary")
    assert r.status_code == 200


def test_colour_rules_count_shape(client):
    r = client.get("/api/v1/can/colour-rules/count/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert isinstance(data["rule_count"], int)
    assert data["rule_count"] >= 0


# ── Round 798: Alert rule stats condensed summary ────────────────────────────

def test_alert_rule_stats_unknown(client):
    r = client.get("/api/v1/can/alerts/rules/no_such_798/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 799: Event script run condensed summary ────────────────────────────

def test_eventscript_run_summary_unknown(client):
    r = client.get("/api/v1/eventscripts/no_such_799/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 800: Active jobs count condensed summary ───────────────────────────

def test_jobs_active_count_returns_200(client):
    r = client.get("/api/v1/jobs/active/count/summary")
    assert r.status_code == 200


def test_jobs_active_count_shape(client):
    r = client.get("/api/v1/jobs/active/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert isinstance(data["active_count"], int)
    assert data["active_count"] >= 0
