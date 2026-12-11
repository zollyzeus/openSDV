"""Panel Designer REST API — save and load panel layouts server-side."""
import uuid

from flask import Blueprint, request

from opensdv.auth import require_role

bp = Blueprint("panel_api", __name__, url_prefix="/api/v1/panels")

_panels = {}   # id -> {id, name, widgets: [...]}


def _json():
    return request.get_json(force=True, silent=True) or {}


@bp.get("")
@require_role("viewer")
def list_panels():
    return {"panels": [{"id": p["id"], "name": p["name"], "widget_count": len(p["widgets"])}
                       for p in _panels.values()]}, 200


@bp.post("")
@require_role("tester")
def create_panel():
    body = _json()
    name = str(body.get("name", "Panel")).strip() or "Panel"
    widgets = body.get("widgets", [])
    if not isinstance(widgets, list):
        return {"error": "widgets must be an array"}, 400
    pid = str(uuid.uuid4())[:8]
    _panels[pid] = {"id": pid, "name": name, "widgets": widgets}
    return _panels[pid], 201


@bp.get("/<pid>")
@require_role("viewer")
def get_panel(pid):
    p = _panels.get(pid)
    if p is None:
        return {"error": "not found"}, 404
    return p, 200


@bp.put("/<pid>")
@require_role("tester")
def update_panel(pid):
    p = _panels.get(pid)
    if p is None:
        return {"error": "not found"}, 404
    body = _json()
    if "name" in body:
        p["name"] = str(body["name"]).strip() or p["name"]
    if "widgets" in body:
        if not isinstance(body["widgets"], list):
            return {"error": "widgets must be an array"}, 400
        p["widgets"] = body["widgets"]
    return p, 200


@bp.delete("/<pid>")
@require_role("tester")
def delete_panel(pid):
    removed = _panels.pop(pid, None)
    return {"deleted": removed is not None}, 200
