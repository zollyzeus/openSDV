"""Background job status, progress, result and cancel. Jobs are created by other endpoints (for example
POST /api/v1/pipeline/run)."""
from flask import Blueprint, request

from opensdv.runtime import jobs

bp = Blueprint("jobs_api", __name__, url_prefix="/api/v1")


@bp.get("/jobs")
def list_jobs():
    kind = request.args.get("kind")
    return {"jobs": [j.to_dict(result=False) for j in jobs.list(kind)]}, 200


@bp.get("/jobs/<job_id>")
def get_job(job_id):
    job = jobs.get(job_id)
    if job is None:
        return {"error": "no such job"}, 404
    return job.to_dict(), 200


@bp.post("/jobs/<job_id>/cancel")
def cancel_job(job_id):
    job = jobs.get(job_id)
    if job is None:
        return {"error": "no such job"}, 404
    if job.status in ("done", "failed", "cancelled"):
        return {"error": f"job already {job.status}", **job.to_dict(result=False)}, 409
    jobs.cancel(job_id)
    return job.to_dict(result=False), 202
