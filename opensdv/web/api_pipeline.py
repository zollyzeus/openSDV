"""V&V pipeline and report REST API."""
from flask import Blueprint, request, send_file
from opensdv.auth import require_role

import opensdv.testing.pipeline as pipeline
from opensdv.web.api_platform import manager as vecu_manager
from opensdv.runtime import dbcs
from opensdv.runtime import jobs
from opensdv.runtime import log
from opensdv.runtime import registry
from opensdv.runtime import scripts
from opensdv.runtime import signals
from opensdv.runtime import trace
import opensdv.testing.reports as reports
from opensdv.core.faults import INJECTOR

bp = Blueprint("pipeline_api", __name__, url_prefix="/api/v1")


def _run_pipeline_job(ctx, spec, base_url):
    """Runs on the job worker. Returns the report with artifact links (the report JSON, once done)."""
    report = pipeline.run(spec, vecu_manager=vecu_manager, registry=registry, scripts=scripts,
                          trace=trace, log=log, dbcs=dbcs, signals=signals, base_url=base_url, ctx=ctx)
    report["artifacts"] = {name: f"/api/v1/reports/{report['run_id']}/{name}"
                           for name in ("report.html", "report.pdf", "report.json", "trace.asc", "trace.blf", "logs.json", "bundle.zip")}
    report.pop("bundle", None)
    return report


@bp.post("/pipeline/run")
@require_role("tester")
def run_pipeline():
    """Starts a pipeline run as a background job and returns 202 at once. Poll GET /api/v1/jobs/<id>
    for status and progress; the report is in `result` when the job is done."""
    spec = request.get_json(silent=True) or {}
    if not spec.get("vecu") and not spec.get("script_ids") and not spec.get("can_nodes"):
        return {"error": "nothing to run: give vecu, can_nodes or script_ids"}, 400
    if spec.get("report_template") is not None:
        if not isinstance(spec["report_template"], str):
            return {"error": "report_template must be Jinja2 template text"}, 400
        try:
            reports.check_template(spec["report_template"])
        except ValueError as e:
            return {"error": str(e)}, 400
    job = jobs.submit("pipeline", _run_pipeline_job, spec, request.host_url.rstrip("/"))
    return {**job.to_dict(result=False), "poll": f"/api/v1/jobs/{job.id}"}, 202


@bp.get("/reports/<run_id>/<artifact>")
def get_report(run_id, artifact):
    path = reports.load(run_id, artifact)
    if path is None:
        return {"error": "no such artifact"}, 404
    mime = {"blf": "application/octet-stream", "html": "text/html", "pdf": "application/pdf", "json": "application/json", "asc": "text/plain", "zip": "application/zip"}
    return send_file(path, mimetype=mime.get(artifact.rsplit(".", 1)[-1], "application/octet-stream"),
                     as_attachment=artifact.endswith((".zip", ".asc", ".pdf", ".blf")))


@bp.get("/reports/<run_id>/junit.xml")
def get_junit_report(run_id):
    """Return a JUnit XML document for a completed pipeline run."""
    path = reports.load(run_id, "report.json")
    if path is None:
        return {"error": "no such run"}, 404
    import json as _json
    from opensdv.testing.junit import build_junit_xml, pipeline_report_to_junit
    report_data = _json.loads(path.read_text(encoding="utf-8"))
    units = pipeline_report_to_junit(report_data)
    xml_body = build_junit_xml(units, suite_name=report_data.get("name", "opensdv"))
    from flask import Response
    return Response('<?xml version="1.0" encoding="UTF-8"?>\n' + xml_body + "\n",
                    content_type="application/xml; charset=utf-8")


@bp.get("/reports/<run_id>/render")
def render_report(run_id):
    """Render an existing run's report.json with a named template and return the text.
    Query param: template=<name> (required). Content-type is text/markdown for .md names, else text/html."""
    template_name = request.args.get("template", "")
    if not template_name:
        return {"error": "template query parameter is required", "available": sorted(reports.list_templates())}, 400
    try:
        source = reports.get_template_source(template_name)
    except KeyError as e:
        return {"error": str(e), "available": sorted(reports.list_templates())}, 404
    path = reports.load(run_id, "report.json")
    if path is None:
        return {"error": f"no report found for run {run_id!r}"}, 404
    import json as _json
    report_data = _json.loads(path.read_text(encoding="utf-8"))
    try:
        text = reports.render_text(report_data, source)
    except Exception as e:
        return {"error": f"template render failed: {e}"}, 500
    content_type = "text/markdown" if template_name.endswith(".md") or template_name.endswith(".md.j2") else "text/html"
    from flask import Response
    return Response(text, content_type=f"{content_type}; charset=utf-8")


@bp.get("/reports/templates")
def list_report_templates():
    """List all available named templates (built-ins, user-uploaded, and plugin-registered)."""
    return {"templates": {name: {"length": len(src)} for name, src in reports.list_templates().items()}}


@bp.post("/reports/templates")
@require_role("tester")
def upload_report_template():
    """Upload a named Jinja2 template. Body: {name, source}."""
    body = request.get_json(silent=True) or {}
    name, source = body.get("name", ""), body.get("source", "")
    if not name or not isinstance(source, str):
        return {"error": "name and source are required"}, 400
    try:
        reports.save_template(name, source)
    except ValueError as e:
        return {"error": str(e)}, 400
    return {"name": name, "length": len(source)}, 201


@bp.delete("/reports/templates/<name>")
@require_role("tester")
def delete_report_template(name):
    """Delete a user-uploaded named template. Returns 404 if not found (built-ins cannot be deleted)."""
    if name in reports._BUILTIN_NAMES:
        return {"error": f"{name!r} is a built-in template and cannot be deleted"}, 403
    from opensdv import plugins
    if name in plugins.list_names("report_template"):
        return {"error": f"{name!r} is plugin-registered and cannot be deleted via REST"}, 403
    if not (reports.USER_TEMPLATES_DIR / name).exists():
        return {"error": f"no user-uploaded template named {name!r}"}, 404
    reports.delete_template(name)
    return {}, 204


@bp.put("/faults")
def set_faults():
    try:
        INJECTOR.set_rules((request.get_json(silent=True) or {}).get("rules", []))
    except (ValueError, TypeError) as e:
        return {"error": str(e)}, 400
    return {"rules": INJECTOR.rules, "stats": INJECTOR.stats}, 200


@bp.delete("/faults")
def clear_faults():
    INJECTOR.clear()
    return {"rules": []}, 200
