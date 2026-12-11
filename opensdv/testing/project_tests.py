"""Run a project's test units from the command line (CI entry point).

    python3 -m opensdv test <project-file-or-saved-name> [--unit NAME] [--junit out.xml]
                                                          [--coverage [out.json]] [--reqs reqs.csv]
                                                          [--parallel]

The project is imported into a platform started in this process on a free local port, so test units
that talk to the bus through testkit reach it over REST. Each test unit file runs as its own process
through opensdv.testing.unit_runner, the same mechanism as POST /api/v1/testunits/<id>/run.

With --parallel, all selected test unit files are launched concurrently (one subprocess each); their
results are printed in original script order as soon as all have finished. Without --parallel (the
default), units run sequentially and each unit's output prints before the next starts.

Exit codes: 0 all cases passed; 1 any case failed or errored, or no test case ran; 2 the project or
the --unit name could not be found or read.
"""
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from opensdv import PROJECT_ROOT
from opensdv import project
from opensdv.testing.junit import write_junit_xml

UNIT_TIMEOUT_S = 300


class RunnerError(Exception):
    """Project or unit selection could not be used. The CLI reports it and exits 2."""


def load_project_doc(target):
    """Accept a path to a .opensdv.json file, or the name of a project saved with project.save_named()."""
    path = Path(target)
    try:
        if path.is_file():
            return json.loads(path.read_text())
        file_name = target if target.endswith(".opensdv.json") else f"{project.safe_name(target)}.opensdv.json"
        return project.load_saved(file_name)
    except (OSError, ValueError) as e:  # ProjectError is a ValueError
        raise RunnerError(f"cannot load project {target!r}: {e}")


def _select_scripts(all_scripts, unit):
    if unit is None:
        return list(all_scripts)
    chosen = [s for s in all_scripts if unit in (s["name"], Path(s["name"]).stem)]
    if not chosen:
        names = ", ".join(s["name"] for s in all_scripts) or "none"
        raise RunnerError(f"no test unit named {unit!r} in the project (available: {names})")
    return chosen


def _run_unit_process(path, base_url, timeout):
    env = {**os.environ, "PYTHONPATH": str(PROJECT_ROOT), "OPENSDV_URL": base_url, "PYTHONUNBUFFERED": "1"}
    try:
        proc = subprocess.run([sys.executable, "-m", "opensdv.testing.unit_runner", "--file", path],
                              capture_output=True, text=True, timeout=timeout, env=env, cwd=str(PROJECT_ROOT))
    except subprocess.TimeoutExpired:
        return {"load_error": f"test unit timed out after {timeout}s", "results": [], "summary": {}}
    line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT:")), None)
    if line is None:
        return {"load_error": (proc.stderr or "").strip()[-800:] or "no result from test unit",
                "results": [], "summary": {}}
    return json.loads(line[len("RESULT:"):])


def _format_unit(name, result, out):
    """Print one unit's verdict lines; return (passed, failed, errors, skipped) counts for this unit."""
    if result.get("load_error"):
        out(f"== {name}")
        out(f"  ERROR  load")
        for line in result["load_error"].splitlines() or [""]:
            out(f"         {line}")
        return 0, 0, 1, 0
    results = result.get("results") or []
    out(f"== {name}")
    if not results:
        out("  SKIP   no test cases in this file")
        return 0, 0, 0, 1
    counts = {"pass": 0, "fail": 0, "error": 0}
    for r in results:
        verdict = r["verdict"]
        counts[verdict] = counts.get(verdict, 0) + 1
        label = {"pass": "PASS", "fail": "FAIL", "error": "ERROR"}.get(verdict, verdict.upper())
        out(f"  {label:<6} {r.get('group') or 'Default'} / {r['name']}  ({r.get('duration_s', 0.0):.3f}s)")
        if verdict != "pass" and r.get("message"):
            for line in r["message"].splitlines():
                out(f"         {line}")
    return counts["pass"], counts["fail"], counts["error"], 0


def _run_units_parallel(selected, base_url, timeout, out):
    """Run all selected units concurrently; print results in script order once all finish."""
    futures = {}
    with ThreadPoolExecutor(max_workers=len(selected)) as pool:
        for s in selected:
            futures[pool.submit(_run_unit_process, s["path"], base_url, timeout)] = s
        done = {f: f.result() for f in as_completed(futures)}
    units, totals = [], {"pass": 0, "fail": 0, "error": 0, "skip": 0}
    for s in selected:
        future = next(f for f, sc in futures.items() if sc is s)
        result = done[future]
        units.append({"name": s["name"], "results": result.get("results") or [],
                      "load_error": result.get("load_error")})
        p, f, e, sk = _format_unit(s["name"], result, out)
        totals["pass"] += p
        totals["fail"] += f
        totals["error"] += e
        totals["skip"] += sk
    return units, totals


def run_project(target, *, unit=None, junit=None, coverage=None, reqs=None, parallel=False,
                timeout=UNIT_TIMEOUT_S, out=print):
    """Run the project's test units and return the process exit code."""
    doc = load_project_doc(target)
    from opensdv.runtime import channels, dbcs, registry, scripts
    from opensdv.core.faults import INJECTOR
    from opensdv.web.api_platform import manager as vecu_manager
    try:
        summary = project.import_project(doc, vecus=vecu_manager, registry=registry, dbcs=dbcs,
                                         binaries=vecu_manager.store, scripts=scripts, injector=INJECTOR,
                                         replace=True)
    except project.ProjectError as e:
        raise RunnerError(f"cannot import project {target!r}: {e}")
    selected = _select_scripts(list(scripts.scripts.values()), unit)

    # Start the platform in this process: bus monitors, then REST on a free local port.
    from werkzeug.serving import make_server
    from opensdv.web.app import create_app
    channels.start_all()
    server = make_server("127.0.0.1", 0, create_app(), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    mode = "parallel" if parallel and len(selected) > 1 else "sequential"
    out(f"Project: {summary['name'] or target} ({len(selected)} test unit file(s), "
        f"platform at {base_url}, {mode})")
    try:
        if mode == "parallel":
            units, totals = _run_units_parallel(selected, base_url, timeout, out)
        else:
            units, totals = [], {"pass": 0, "fail": 0, "error": 0, "skip": 0}
            for s in selected:
                result = _run_unit_process(s["path"], base_url, timeout)
                units.append({"name": s["name"], "results": result.get("results") or [],
                              "load_error": result.get("load_error")})
                p, f, e, sk = _format_unit(s["name"], result, out)
                totals["pass"] += p
                totals["fail"] += f
                totals["error"] += e
                totals["skip"] += sk
    finally:
        server.shutdown()

    if junit:
        write_junit_xml(units, junit)
        out(f"JUnit XML written to {junit}")
    if coverage is not None or reqs is not None:
        from opensdv.testing.coverage import build_coverage, get_store, load_requirements_csv
        requirement_ids = None
        if reqs:
            try:
                requirement_ids = load_requirements_csv(reqs)
            except OSError as e:
                out(f"warning: cannot read requirements file {reqs!r}: {e}")
        cov = build_coverage(units, requirement_ids=requirement_ids)
        project_name = doc.get("name") or target
        get_store().save(cov, project_name=project_name)
        if coverage is not None:
            s = cov["summary"]
            out(f"Coverage: {s['covered']} covered, {s['failing']} failing, {s['untested']} untested "
                f"({s['total']} requirements)")
            for row in cov["requirements"]:
                flag = {"covered": "OK", "failing": "FAIL", "untested": "UNTESTED"}.get(row["status"], row["status"])
                out(f"  {flag:<8} {row['id']}")
            if cov.get("unknown"):
                out(f"  (unknown: {', '.join(cov['unknown'])})")
            if coverage != "-":
                Path(coverage).write_text(json.dumps(cov, indent=2))
                out(f"Coverage JSON written to {coverage}")
    if totals["skip"]:
        out(f"Skipped {totals['skip']} unit file(s) with no test cases")
    out(f"Summary: {totals['pass']} passed, {totals['fail']} failed, {totals['error']} errors")
    if totals["fail"] or totals["error"]:
        return 1
    if totals["pass"] == 0:
        out("No test cases ran")
        return 1
    return 0
