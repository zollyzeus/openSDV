"""Plugin API: list registered extension points, and import a file through a plugin `import_format`."""
from flask import Blueprint, request

from opensdv import plugins
from opensdv.auth import require_role
from opensdv.runtime import dbcs, log

bp = Blueprint("plugins_api", __name__, url_prefix="/api/v1")


@bp.get("/plugins")
@require_role("viewer")
def list_plugins():
    points = {p: plugins.list_names(p) for p in plugins.REGISTRY.points()}
    return {"extension_points": points,
            "load_errors": [{"source": s, "error": e} for s, e in plugins.load_errors]}


# ── Round 111: Plugin registry REST ────────────────────────────────────────────

@bp.get("/plugins/<extension_point>")
@require_role("viewer")
def list_extension_point(extension_point):
    names = plugins.list_names(extension_point)
    return {"extension_point": extension_point, "plugins": names, "count": len(names)}, 200


@bp.delete("/plugins/<extension_point>/<name>")
@require_role("admin")
def unregister_plugin(extension_point, name):
    if not plugins.REGISTRY.has(extension_point, name):
        return {"error": f"no {name!r} in {extension_point!r}"}, 404
    plugins.REGISTRY.unregister(extension_point, name)
    log.add(f"Plugin unregistered: {extension_point}/{name}", source="plugins")
    return {"unregistered": name, "extension_point": extension_point}, 200


# ── Round 112: Security algorithm plugins REST ──────────────────────────────────

@bp.get("/plugins/security_algorithm")
@require_role("viewer")
def list_security_algorithms():
    from opensdv.protocols import security as sec
    names = sec.names()
    return {"algorithms": names, "count": len(names)}, 200


@bp.post("/plugins/security_algorithm")
@require_role("admin")
def register_security_algorithm():
    """Register a named security algorithm by providing its XOR mask (for testing)
    or by providing a Python expression `key(seed)` evaluated as a lambda."""
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return {"error": "name is required"}, 400
    from opensdv.protocols import security as sec
    if "xor_mask" in body:
        mask = int(body["xor_mask"], 0) if isinstance(body["xor_mask"], str) else int(body["xor_mask"])
        sec.register(name, lambda seed, m=mask: seed ^ m)
        log.add(f"Security algorithm registered: {name} (xor_mask)", source="plugins")
        return {"registered": name, "type": "xor"}, 201
    return {"error": "provide xor_mask to register an algorithm"}, 400


@bp.post("/import/<fmt>")
def import_with_plugin(fmt):
    """Upload a file in a plugin-defined format. The plugin converts it to DBC text, which is then stored
    exactly like an uploaded DBC, so every DBC consumer (signals, trace decode, nodes) works unchanged."""
    f = request.files.get("file")
    if f is None:
        return {"error": "missing 'file'"}, 400
    if not plugins.REGISTRY.has("import_format", fmt):
        return {"error": f"no import format {fmt!r}",
                "available": plugins.list_names("import_format")}, 404
    try:
        dbc_text = plugins.get("import_format", fmt)(f.read().decode("utf-8", errors="strict"))
        if not isinstance(dbc_text, str):
            raise TypeError("import_format plugins must return DBC text")
        rec = dbcs.add(f.filename, dbc_text)
    except Exception as e:  # any plugin or parse failure is a bad request, not a server crash
        return {"error": f"cannot import {fmt}: {type(e).__name__}: {e}"}, 400
    log.add(f"DBC imported via plugin format {fmt}: {rec['filename']} ({rec['message_count']} messages)",
            source="plugins")
    return {**rec, "format": fmt}, 201
