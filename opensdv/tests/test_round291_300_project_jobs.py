"""Rounds 291-300: Project file extensions and Jobs API extensions."""
import time
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def saved_project(client):
    """Save a project on the platform and return its filename."""
    r = client.post("/api/v1/project/save", json={"name": "test_project_291"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["file"]


@pytest.fixture
def saved_template(client):
    """Save a template on the platform and return its filename."""
    r = client.post("/api/v1/project/templates", json={"name": "test_template_291"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["file"]


def _submit_test_job(client):
    """Submit a test job and return its id."""
    from opensdv.runtime import jobs as _jobs

    def _noop(ctx):
        time.sleep(0.01)
        return {"ok": True}

    return _jobs.submit("test_proj_job", _noop).id


# ── Round 291: Project summary ────────────────────────────────────────────────

def test_project_summary_returns_200(client):
    r = client.get("/api/v1/project/summary")
    assert r.status_code == 200


def test_project_summary_shape(client):
    r = client.get("/api/v1/project/summary")
    data = r.get_json()
    assert "saved_count" in data
    assert "template_count" in data
    assert "saved" in data
    assert "templates" in data


def test_project_summary_count(client, saved_project):
    r = client.get("/api/v1/project/summary")
    assert r.get_json()["saved_count"] >= 1


# ── Round 292: Project saved file details ─────────────────────────────────────

def test_project_saved_get_unknown(client):
    r = client.get("/api/v1/project/saved/no_such.opensdv.json")
    assert r.status_code == 404


def test_project_saved_get_returns_200(client, saved_project):
    r = client.get(f"/api/v1/project/saved/{saved_project}")
    assert r.status_code == 200


def test_project_saved_get_shape(client, saved_project):
    r = client.get(f"/api/v1/project/saved/{saved_project}")
    data = r.get_json()
    assert "file" in data
    assert "name" in data


# ── Round 293: Project saved file delete ──────────────────────────────────────

def test_project_saved_delete_invalid(client):
    r = client.delete("/api/v1/project/saved/bad_name.json")
    assert r.status_code == 400


def test_project_saved_delete_unknown(client):
    r = client.delete("/api/v1/project/saved/no_such.opensdv.json")
    assert r.status_code == 404


def test_project_saved_delete_returns_200(client, saved_project):
    r = client.delete(f"/api/v1/project/saved/{saved_project}")
    assert r.status_code == 200


def test_project_saved_delete_removes_it(client, saved_project):
    client.delete(f"/api/v1/project/saved/{saved_project}")
    r = client.get(f"/api/v1/project/saved/{saved_project}")
    assert r.status_code == 404


# ── Round 294: Project template file details ──────────────────────────────────

def test_project_template_get_unknown(client):
    r = client.get("/api/v1/project/templates/no_such.opensdv.json")
    assert r.status_code == 404


def test_project_template_get_returns_200(client, saved_template):
    r = client.get(f"/api/v1/project/templates/{saved_template}")
    assert r.status_code == 200


def test_project_template_get_shape(client, saved_template):
    r = client.get(f"/api/v1/project/templates/{saved_template}")
    data = r.get_json()
    assert "file" in data
    assert "name" in data


# ── Round 295: Project template file delete ───────────────────────────────────

def test_project_template_delete_invalid(client):
    r = client.delete("/api/v1/project/templates/bad_name.json")
    assert r.status_code == 400


def test_project_template_delete_unknown(client):
    r = client.delete("/api/v1/project/templates/no_such.opensdv.json")
    assert r.status_code == 404


def test_project_template_delete_returns_200(client, saved_template):
    r = client.delete(f"/api/v1/project/templates/{saved_template}")
    assert r.status_code == 200


def test_project_template_delete_removes_it(client, saved_template):
    client.delete(f"/api/v1/project/templates/{saved_template}")
    r = client.get(f"/api/v1/project/templates/{saved_template}")
    assert r.status_code == 404


# ── Round 296: Jobs statistics ────────────────────────────────────────────────

def test_jobs_stats_returns_200(client):
    r = client.get("/api/v1/jobs/stats")
    assert r.status_code == 200


def test_jobs_stats_shape(client):
    r = client.get("/api/v1/jobs/stats")
    data = r.get_json()
    assert "total" in data
    assert "by_status" in data
    assert "by_kind" in data


def test_jobs_stats_counts_job(client):
    jid = _submit_test_job(client)
    import time
    for _ in range(20):
        if client.get(f"/api/v1/jobs/{jid}").get_json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    r = client.get("/api/v1/jobs/stats")
    assert r.get_json()["total"] >= 1


# ── Round 297: Jobs running list ──────────────────────────────────────────────

def test_jobs_running_returns_200(client):
    r = client.get("/api/v1/jobs/running")
    assert r.status_code == 200


def test_jobs_running_shape(client):
    r = client.get("/api/v1/jobs/running")
    data = r.get_json()
    assert "jobs" in data
    assert "count" in data


def test_jobs_running_only_running(client):
    r = client.get("/api/v1/jobs/running")
    for j in r.get_json()["jobs"]:
        assert j["status"] in ("running", "pending")


# ── Round 298: Jobs failed list ───────────────────────────────────────────────

def test_jobs_failed_returns_200(client):
    r = client.get("/api/v1/jobs/failed")
    assert r.status_code == 200


def test_jobs_failed_shape(client):
    r = client.get("/api/v1/jobs/failed")
    data = r.get_json()
    assert "jobs" in data
    assert "count" in data


def test_jobs_failed_only_failed(client):
    r = client.get("/api/v1/jobs/failed")
    for j in r.get_json()["jobs"]:
        assert j["status"] == "failed"


# ── Round 299: Jobs distinct kinds ───────────────────────────────────────────

def test_jobs_kinds_returns_200(client):
    r = client.get("/api/v1/jobs/kinds")
    assert r.status_code == 200


def test_jobs_kinds_shape(client):
    r = client.get("/api/v1/jobs/kinds")
    data = r.get_json()
    assert "kinds" in data
    assert "count" in data


def test_jobs_kinds_is_list(client):
    r = client.get("/api/v1/jobs/kinds")
    assert isinstance(r.get_json()["kinds"], list)


# ── Round 300: Job timeline ───────────────────────────────────────────────────

def test_job_timeline_unknown(client):
    r = client.get("/api/v1/jobs/no_such/timeline")
    assert r.status_code == 404


def test_job_timeline_returns_200(client):
    jid = _submit_test_job(client)
    import time
    for _ in range(20):
        if client.get(f"/api/v1/jobs/{jid}").get_json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    r = client.get(f"/api/v1/jobs/{jid}/timeline")
    assert r.status_code == 200


def test_job_timeline_shape(client):
    jid = _submit_test_job(client)
    import time
    for _ in range(20):
        if client.get(f"/api/v1/jobs/{jid}").get_json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    r = client.get(f"/api/v1/jobs/{jid}/timeline")
    data = r.get_json()
    for key in ("id", "kind", "status", "created_at", "started_at", "finished_at"):
        assert key in data, f"missing key: {key}"
