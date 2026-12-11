"""Rounds 211-220: Script management and job queue extensions."""
import io
import pytest


SCRIPT_TEXT = """\
# minimal test script
print("hello from test")
"""


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def script_id(client):
    r = client.post("/api/v1/scripts",
                    data={"file": (io.BytesIO(SCRIPT_TEXT.encode()), "hello.py")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["id"]


# ── Round 211: get single script ──────────────────────────────────────────────

def test_get_script_unknown(client):
    r = client.get("/api/v1/scripts/nope")
    assert r.status_code == 404


def test_get_script_returns_200(client, script_id):
    r = client.get(f"/api/v1/scripts/{script_id}")
    assert r.status_code == 200


def test_get_script_shape(client, script_id):
    r = client.get(f"/api/v1/scripts/{script_id}")
    data = r.get_json()
    assert "id" in data
    assert "name" in data


# ── Round 212: delete script ──────────────────────────────────────────────────

def test_delete_script_unknown(client):
    r = client.delete("/api/v1/scripts/nope")
    assert r.status_code == 404


def test_delete_script_returns_200(client, script_id):
    r = client.delete(f"/api/v1/scripts/{script_id}")
    assert r.status_code == 200


def test_delete_script_removes_it(client, script_id):
    client.delete(f"/api/v1/scripts/{script_id}")
    r = client.get(f"/api/v1/scripts/{script_id}")
    assert r.status_code == 404


# ── Round 213: rename script ──────────────────────────────────────────────────

def test_rename_script_unknown(client):
    r = client.patch("/api/v1/scripts/nope", json={"name": "new.py"})
    assert r.status_code == 404


def test_rename_script_missing_name(client, script_id):
    r = client.patch(f"/api/v1/scripts/{script_id}", json={})
    assert r.status_code == 400


def test_rename_script_returns_200(client, script_id):
    r = client.patch(f"/api/v1/scripts/{script_id}", json={"name": "renamed.py"})
    assert r.status_code == 200


def test_rename_script_updates_name(client, script_id):
    client.patch(f"/api/v1/scripts/{script_id}", json={"name": "my_test.py"})
    r = client.get(f"/api/v1/scripts/{script_id}")
    assert r.get_json()["name"] == "my_test.py"


# ── Round 214: script run history ────────────────────────────────────────────

def test_script_runs_unknown(client):
    r = client.get("/api/v1/scripts/nope/runs")
    assert r.status_code == 404


def test_script_runs_returns_200(client, script_id):
    r = client.get(f"/api/v1/scripts/{script_id}/runs")
    assert r.status_code == 200


def test_script_runs_shape(client, script_id):
    r = client.get(f"/api/v1/scripts/{script_id}/runs")
    data = r.get_json()
    assert "runs" in data
    assert "count" in data


def test_script_runs_empty_initially(client, script_id):
    r = client.get(f"/api/v1/scripts/{script_id}/runs")
    assert r.get_json()["count"] == 0


# ── Round 215: runs summary ───────────────────────────────────────────────────

def test_runs_summary_returns_200(client):
    r = client.get("/api/v1/runs/summary")
    assert r.status_code == 200


def test_runs_summary_shape(client):
    r = client.get("/api/v1/runs/summary")
    data = r.get_json()
    for key in ("total", "by_status", "pass", "fail", "error"):
        assert key in data, f"missing key: {key}"


# ── Round 216: jobs summary ───────────────────────────────────────────────────

def test_jobs_summary_returns_200(client):
    r = client.get("/api/v1/jobs/summary")
    assert r.status_code == 200


def test_jobs_summary_shape(client):
    r = client.get("/api/v1/jobs/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_status" in data


# ── Round 217: jobs history ───────────────────────────────────────────────────

def test_jobs_history_returns_200(client):
    r = client.get("/api/v1/jobs/history")
    assert r.status_code == 200


def test_jobs_history_shape(client):
    r = client.get("/api/v1/jobs/history")
    data = r.get_json()
    assert "jobs" in data
    assert "total" in data
    assert "limit" in data


def test_jobs_history_invalid_limit(client):
    r = client.get("/api/v1/jobs/history?limit=xyz")
    assert r.status_code == 400


def test_jobs_history_kind_filter(client):
    r = client.get("/api/v1/jobs/history?kind=nonexistent_kind")
    assert r.status_code == 200
    assert r.get_json()["total"] == 0


# ── Round 218: clear jobs history ────────────────────────────────────────────

def test_clear_jobs_history_returns_200(client):
    r = client.delete("/api/v1/jobs/history")
    assert r.status_code == 200


def test_clear_jobs_history_shape(client):
    r = client.delete("/api/v1/jobs/history")
    assert "cleared" in r.get_json()


# ── Round 219: job output ─────────────────────────────────────────────────────

def test_job_output_unknown(client):
    r = client.get("/api/v1/jobs/nope/output")
    assert r.status_code == 404


def _submit_dummy_job(client):
    """Submit a job via the test-unit run or return a synthetic job id."""
    from opensdv.runtime import jobs as _jobs
    import time

    def _noop(ctx):
        time.sleep(0.01)
        return {"done": True}

    job = _jobs.submit("test_dummy", _noop)
    return job.id


def test_job_output_returns_200(client):
    import time
    jid = _submit_dummy_job(client)
    for _ in range(20):
        r = client.get(f"/api/v1/jobs/{jid}/output")
        if r.get_json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert r.status_code == 200


def test_job_output_shape(client):
    jid = _submit_dummy_job(client)
    import time
    for _ in range(20):
        r = client.get(f"/api/v1/jobs/{jid}/output")
        if r.get_json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    data = r.get_json()
    for key in ("id", "kind", "status", "result", "error", "progress", "stage"):
        assert key in data, f"missing key: {key}"


# ── Round 220: job progress update ───────────────────────────────────────────

def test_patch_job_unknown(client):
    r = client.patch("/api/v1/jobs/nope", json={"stage": "x"})
    assert r.status_code == 404


def test_patch_job_returns_200(client):
    jid = _submit_dummy_job(client)
    r = client.patch(f"/api/v1/jobs/{jid}", json={"stage": "running", "progress": 50})
    assert r.status_code == 200


def test_patch_job_updates_fields(client):
    jid = _submit_dummy_job(client)
    client.patch(f"/api/v1/jobs/{jid}", json={"stage": "my_stage", "progress": 75})
    r = client.get(f"/api/v1/jobs/{jid}/output")
    data = r.get_json()
    assert data["stage"] == "my_stage"
    assert data["progress"] == 75


def test_patch_job_invalid_progress(client):
    jid = _submit_dummy_job(client)
    r = client.patch(f"/api/v1/jobs/{jid}", json={"progress": "fast"})
    assert r.status_code == 400
