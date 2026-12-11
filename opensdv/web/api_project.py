"""Project save and load: export the whole configuration, import it back, keep named copies on disk."""
import json

from flask import Blueprint, Response, request
from opensdv.auth import require_role

from opensdv import project
from opensdv.web.api_platform import manager as vecu_manager
from opensdv.web.api_protocols import _odx as odx_store
from opensdv.runtime import dbcs
from opensdv.runtime import log
from opensdv.runtime import registry
from opensdv.runtime import scripts
from opensdv.core.faults import INJECTOR
from opensdv.runstate import state as run_state

bp = Blueprint("project_api", __name__, url_prefix="/api/v1")


def _export(name):
    return project.export_project(name, vecus=vecu_manager, registry=registry, dbcs=dbcs,
                                  binaries=vecu_manager.store, scripts=scripts, injector=INJECTOR,
                                  odx_store=odx_store)


def _import(doc, replace):
    summary = project.import_project(doc, vecus=vecu_manager, registry=registry, dbcs=dbcs,
                                     binaries=vecu_manager.store, scripts=scripts, injector=INJECTOR,
                                     odx_store=odx_store, replace=replace)
    if replace:
        run_state.reset_wanted()  # the items it wanted back were part of the replaced configuration
    run_state.set_project(summary["name"])
    run_state.save(vecu_manager, registry)
    return summary


@bp.get("/project")
def export_download():
    name = request.args.get("name", "opensdv-project")
    try:
        doc = _export(name)
    except project.ProjectError as e:
        return {"error": str(e)}, 409
    fname = project.safe_name(name) + ".opensdv.json"
    return Response(json.dumps(doc, indent=2), mimetype="application/json",
                    headers={"Content-Disposition": f"attachment; filename={fname}"})


@bp.post("/project/import")
@require_role("admin")
def import_upload():
    replace = request.args.get("replace", "1") != "0"
    f = request.files.get("file")
    try:
        doc = json.loads(f.read()) if f is not None else (request.get_json(silent=True) or {})
        summary = _import(doc, replace)
    except (ValueError, project.ProjectError) as e:
        return {"error": str(e)}, 400
    log.add(f"Project imported: {summary['name'] or 'unnamed'} ({summary['vecus']} vECUs, "
            f"{summary['can_nodes']} nodes, {summary['scripts']} scripts)", source="project")
    return {"imported": summary}, 200


@bp.post("/project/save")
@require_role("admin")
def save_on_platform():
    name = (request.get_json(silent=True) or {}).get("name", "")
    try:
        doc = _export(name)
        path = project.save_named(doc)
    except project.ProjectError as e:
        return {"error": str(e)}, 400
    log.add(f"Project saved on platform: {path.name}", source="project")
    return {"file": path.name, "name": doc["name"]}, 201


@bp.get("/project/saved")
def list_saved():
    return {"projects": project.list_saved()}, 200


@bp.post("/project/saved/<file_name>/load")
def load_saved(file_name):
    replace = request.args.get("replace", "1") != "0"
    try:
        summary = _import(project.load_saved(file_name), replace)
    except (ValueError, project.ProjectError) as e:
        return {"error": str(e)}, 400
    log.add(f"Project loaded: {file_name}", source="project")
    return {"imported": summary}, 200


@bp.post("/project/templates")
def save_template_on_platform():
    """Saves the current configuration as a reusable template (listed apart from named saves)."""
    name = (request.get_json(silent=True) or {}).get("name", "")
    try:
        doc = _export(name)
        path = project.save_template(doc)
    except project.ProjectError as e:
        return {"error": str(e)}, 400
    log.add(f"Project template saved on platform: {path.name}", source="project")
    return {"file": path.name, "name": doc["name"]}, 201


@bp.get("/project/templates")
def list_templates():
    return {"templates": project.list_templates()}, 200


@bp.post("/project/templates/<file_name>/load")
def load_template(file_name):
    replace = request.args.get("replace", "1") != "0"
    try:
        summary = _import(project.load_template(file_name), replace)
    except (ValueError, project.ProjectError) as e:
        return {"error": str(e)}, 400
    log.add(f"Project template loaded: {file_name}", source="project")
    return {"imported": summary}, 200
