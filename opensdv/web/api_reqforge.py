"""reqforge REST API: requirements CRUD, baselines, CSV/ReqIF import-export.

  GET    /api/v1/reqforge/requirements                 — list (filters: type, status, ecu, q)
  POST   /api/v1/reqforge/requirements                 — create
  GET    /api/v1/reqforge/requirements/<id>             — fetch one
  PATCH  /api/v1/reqforge/requirements/<id>             — update fields
  DELETE /api/v1/reqforge/requirements/<id>             — delete
  POST   /api/v1/reqforge/requirements/<id>/links        — add a link {type, ref}
  DELETE /api/v1/reqforge/requirements/<id>/links         — remove a link {type, ref}
  GET    /api/v1/reqforge/types                          — the fixed vocab (types, statuses, etc.)
  GET    /api/v1/reqforge/baselines                      — list baselines
  POST   /api/v1/reqforge/baselines                      — create one {name}
  GET    /api/v1/reqforge/baselines/<name>                — fetch a baseline snapshot
  GET    /api/v1/reqforge/baselines/<name>/diff           — diff live store vs a baseline
  GET    /api/v1/reqforge/export.csv                      — CSV export
  POST   /api/v1/reqforge/import.csv                      — CSV import (body: csv text)
  GET    /api/v1/reqforge/export.reqif                    — ReqIF export
  POST   /api/v1/reqforge/import.reqif                     — ReqIF import (body: xml text)
  GET    /api/v1/reqforge/rtm-rows                         — RTM rows generated from live data
"""
from flask import Blueprint, Response, jsonify, request

from opensdv.auth import require_role
from opensdv.core.reqforge import LINK_TYPES, STATUSES, TYPES, VERIFICATION_METHODS, get_store

bp = Blueprint("reqforge", __name__, url_prefix="/api/v1/reqforge")


@bp.get("/types")
def types():
    return jsonify({"types": TYPES, "statuses": STATUSES,
                     "verification_methods": VERIFICATION_METHODS, "link_types": LINK_TYPES})


@bp.get("/requirements")
@require_role("viewer")
def list_requirements():
    return jsonify({"requirements": get_store().list(
        type=request.args.get("type"), status=request.args.get("status"),
        ecu=request.args.get("ecu"), q=request.args.get("q"),
    )})


@bp.post("/requirements")
@require_role("tester")
def create_requirement():
    body = request.get_json(force=True) or {}
    required = {"text", "type", "verification_method"}
    missing = required - set(body)
    if missing:
        return jsonify({"error": f"missing field(s): {sorted(missing)}"}), 400
    try:
        rec = get_store().add(
            text=body["text"], type=body["type"], verification_method=body["verification_method"],
            id=body.get("id"), rationale=body.get("rationale", ""), priority=body.get("priority", "P3"),
            status=body.get("status", "draft"), links=body.get("links"),
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(rec), 201


@bp.get("/requirements/<req_id>")
@require_role("viewer")
def get_requirement(req_id):
    rec = get_store().get(req_id)
    if rec is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(rec)


@bp.patch("/requirements/<req_id>")
@require_role("tester")
def patch_requirement(req_id):
    body = request.get_json(force=True) or {}
    try:
        rec = get_store().update(req_id, **body)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if rec is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(rec)


@bp.delete("/requirements/<req_id>")
@require_role("admin")
def delete_requirement(req_id):
    if not get_store().delete(req_id):
        return jsonify({"error": "not found"}), 404
    return "", 204


@bp.post("/requirements/<req_id>/links")
@require_role("tester")
def add_link(req_id):
    body = request.get_json(force=True) or {}
    if not body.get("type") or not body.get("ref"):
        return jsonify({"error": "type and ref required"}), 400
    try:
        rec = get_store().add_link(req_id, body["type"], body["ref"])
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if rec is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(rec), 201


@bp.delete("/requirements/<req_id>/links")
@require_role("tester")
def remove_link(req_id):
    body = request.get_json(force=True) or {}
    if not body.get("type") or not body.get("ref"):
        return jsonify({"error": "type and ref required"}), 400
    rec = get_store().remove_link(req_id, body["type"], body["ref"])
    if rec is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(rec)


@bp.get("/baselines")
@require_role("viewer")
def list_baselines():
    return jsonify({"baselines": get_store().list_baselines()})


@bp.post("/baselines")
@require_role("admin")
def create_baseline():
    body = request.get_json(force=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name required"}), 400
    try:
        rec = get_store().create_baseline(name)
    except ValueError as e:
        return jsonify({"error": str(e)}), 409
    return jsonify(rec), 201


@bp.get("/baselines/<name>")
@require_role("viewer")
def get_baseline(name):
    rec = get_store().get_baseline(name)
    if rec is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(rec)


@bp.get("/baselines/<name>/diff")
@require_role("viewer")
def diff_baseline(name):
    diff = get_store().diff_baseline(name)
    if diff is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(diff)


@bp.get("/export.csv")
@require_role("viewer")
def export_csv():
    return Response(get_store().export_csv(), mimetype="text/csv")


@bp.post("/import.csv")
@require_role("tester")
def import_csv():
    text = request.get_data(as_text=True)
    if not text:
        return jsonify({"error": "empty body"}), 400
    try:
        result = get_store().import_csv(text)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(result), 201


@bp.get("/export.reqif")
@require_role("viewer")
def export_reqif():
    return Response(get_store().export_reqif(), mimetype="application/xml")


@bp.post("/import.reqif")
@require_role("tester")
def import_reqif():
    text = request.get_data(as_text=True)
    if not text:
        return jsonify({"error": "empty body"}), 400
    try:
        result = get_store().import_reqif(text)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(result), 201


@bp.get("/rtm-rows")
@require_role("viewer")
def rtm_rows():
    return jsonify({"rows": get_store().generate_rtm_rows()})
