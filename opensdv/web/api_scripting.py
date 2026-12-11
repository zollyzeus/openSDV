"""Event scripts, system variables and DBC text (used by the runner)."""
from pathlib import Path

from flask import Blueprint, request

from opensdv.runtime import dbcs, log, scripts, sysvars, script_runs
from opensdv.scripting import capl
from opensdv.scripting.capl_parser import CaplError

bp = Blueprint("scripting_api", __name__, url_prefix="/api/v1")


@bp.get("/sysvars")
def list_sysvars():
    return {"sysvars": sysvars.snapshot()}, 200


@bp.get("/sysvars/<name>")
def get_sysvar(name):
    entry = sysvars.snapshot().get(name)
    return (entry, 200) if entry else ({"error": "unknown system variable"}, 404)


@bp.put("/sysvars/<name>")
def put_sysvar(name):
    body = request.get_json(silent=True) or {}
    if "value" not in body:
        return {"error": "body must contain 'value'"}, 400
    return sysvars.set(name, body["value"]), 200


@bp.delete("/sysvars/<name>")
def delete_sysvar(name):
    existed = sysvars.values.pop(name, None) is not None
    return ({"deleted": name}, 200) if existed else ({"error": "unknown system variable"}, 404)


@bp.get("/dbc/<dbc_id>/text")
def dbc_text(dbc_id):
    rec = dbcs.databases.get(dbc_id)
    if rec is None:
        return {"error": "unknown database"}, 404
    text = (dbcs.root / dbc_id / rec["record"]["filename"]).read_text()
    return text, 200, {"Content-Type": "text/plain"}


@bp.get("/eventscripts")
def list_event_scripts():
    return {"runs": script_runs.list()}, 200


@bp.post("/capl/scripts")
def upload_capl_script():
    """Upload a CAPL (.can) event script. It is translated to a Python event script (opensdv/scripting/capl.py)
    and stored like any other script, so it starts with POST /eventscripts/<id>/start. Only the supported CAPL
    subset is accepted; anything else is rejected here with the line number, before anything is stored."""
    f = request.files.get("file")
    if f is None:
        return {"error": "missing 'file'"}, 400
    if not f.filename.lower().endswith(".can"):
        return {"error": "CAPL scripts must have a .can extension"}, 400
    try:
        text = f.read().decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return {"error": "CAPL script must be UTF-8 text"}, 400
    try:
        python_text = capl.translate(text)
    except CaplError as e:
        return {"error": str(e), "line": e.line}, 400
    stem = Path(f.filename).stem
    rec = scripts.add(f"{stem}.py", python_text)
    return {**rec, "source": f.filename}, 201


@bp.post("/eventscripts/<script_id>/start")
def start_event_script(script_id):
    rec = scripts.scripts.get(script_id)
    if rec is None:
        return {"error": "unknown script"}, 404
    body = request.get_json(silent=True) or {}
    database_path = None
    if body.get("dbc_id"):
        drec = dbcs.databases.get(body["dbc_id"])
        if drec is None:
            return {"error": "unknown DBC"}, 404
        database_path = dbcs.root / body["dbc_id"] / drec["record"]["filename"]
    script_runs.platform_url = request.host_url.rstrip("/")
    run = script_runs.start(rec["path"], rec["name"], channel=body.get("channel", "vcan0"),
                            database_path=database_path, budget_ms=float(body.get("budget_ms", 10.0)))
    return run, 201


@bp.post("/eventscripts/<run_id>/stop")
def stop_event_script(run_id):
    try:
        return script_runs.stop(run_id), 200
    except KeyError:
        return {"error": "unknown run"}, 404


# ---- test units (8.2) -------------------------------------------------------
import json as _json
import os as _os
import subprocess as _subprocess
import sys as _sys
import time as _time
from pathlib import Path as _Path

from opensdv.config import RUNTIME_DIR as _RUNTIME
from opensdv.runtime import jobs as _jobs
from opensdv.testing import reports as _reports

_unit_runs = []
_ROOT = _Path(__file__).resolve().parent.parent.parent


def _run_test_unit_job(ctx, rec, timeout_s, base_url):
    """Job worker: run the test unit subprocess and return the run dict as the job result."""
    env = {**_os.environ, "PYTHONPATH": str(_ROOT), "OPENSDV_URL": base_url}
    started = _time.time()
    ctx.progress(10, "running")
    try:
        proc = _subprocess.run([_sys.executable, "-m", "opensdv.testing.unit_runner", "--file", rec["path"]],
                               capture_output=True, text=True, timeout=timeout_s, env=env, cwd=str(_ROOT))
        line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT:")), None)
        result = _json.loads(line[len("RESULT:"):]) if line else {"load_error": proc.stderr[-800:] or "no result",
                                                                    "results": [], "summary": {}}
    except _subprocess.TimeoutExpired:
        result = {"load_error": f"test unit timed out after {timeout_s}s", "results": [], "summary": {}}
    run = {"id": _reports.new_id(), "script": rec["name"], "started": started,
           "duration_s": round(_time.time() - started, 3), **result}
    _unit_runs.append(run)
    del _unit_runs[:-100]
    # Persist coverage whenever any result references a requirement ID
    if any(r.get("requirements") for r in (result.get("results") or [])):
        try:
            from opensdv.testing.coverage import build_coverage, get_store
            units = [{"name": run["script"], "results": result.get("results") or [], "load_error": None}]
            get_store().save(build_coverage(units), project_name=run["script"], run_id=run["id"])
        except Exception:
            pass
    verdict = run.get("summary", {}).get("verdict", "error")
    log.add(f"Test unit {rec['name']}: {verdict} ({run.get('summary', {}).get('pass', 0)} pass, "
            f"{run.get('summary', {}).get('fail', 0)} fail, {run.get('summary', {}).get('error', 0)} error)",
            level="INFO" if verdict == "pass" else "ERROR", source="tests")
    ctx.progress(100, "done")
    return run


@bp.post("/testunits/<script_id>/run")
def run_test_unit(script_id):
    """Submit a test unit as a background job. Returns 202 with job_id; poll GET /api/v1/jobs/<id>."""
    rec = scripts.scripts.get(script_id)
    if rec is None:
        return {"error": "unknown script"}, 404
    body = request.get_json(silent=True) or {}
    timeout_s = int(body.get("timeout_s", 300))
    base_url = request.host_url.rstrip("/")
    job = _jobs.submit("testunit", _run_test_unit_job, rec, timeout_s, base_url)
    return {**job.to_dict(result=False), "poll": f"/api/v1/jobs/{job.id}"}, 202


@bp.get("/testunits/runs")
def list_test_unit_runs():
    return {"runs": _unit_runs[-50:]}, 200


@bp.get("/testunits/coverage")
def requirement_coverage():
    """Requirement coverage from the most recent run of each test unit this process has run.
    Optional ?requirements=REQ-1,REQ-2 limits the report to a fixed list; without it, every ID the tests
    reference is reported. Falls back to the persisted CoverageStore when no in-process runs exist."""
    from opensdv.testing.coverage import build_coverage, get_store
    wanted = request.args.get("requirements")
    ids = [i.strip() for i in wanted.split(",") if i.strip()] if wanted is not None else None
    if _unit_runs:
        latest = {}
        for run in _unit_runs:
            latest[run["script"]] = run
        units = [{"name": r["script"], "results": r.get("results") or [], "load_error": r.get("load_error")}
                 for r in latest.values()]
        return {**build_coverage(units, ids), "units": [u["name"] for u in units], "source": "memory"}, 200
    stored = get_store().latest()
    if stored is not None:
        reqs = stored.get("requirements", [])
        if ids is not None:
            id_set = set(ids)
            reqs = [r for r in reqs if r["id"] in id_set]
        return {"requirements": reqs, "unknown": stored.get("unknown", []),
                "summary": stored.get("summary", {}), "units": [],
                "source": "store", "stored_at": stored.get("timestamp")}, 200
    return {"requirements": [], "unknown": [], "summary": {"covered": 0, "failing": 0, "untested": 0, "total": 0},
            "units": [], "source": "none"}, 200
