"""REST API for SIL Kit bridge management and Python participant control.

Endpoints:
  GET    /api/v1/silkit/bridges          — list all bridges
  POST   /api/v1/silkit/bridges          — create a bridge (classic or CAN FD via fd:true)
  GET    /api/v1/silkit/bridges/<id>     — describe a bridge
  POST   /api/v1/silkit/bridges/<id>/start  — start a bridge
  POST   /api/v1/silkit/bridges/<id>/stop   — stop a bridge
  DELETE /api/v1/silkit/bridges/<id>     — stop and delete a bridge
  GET    /api/v1/silkit/available        — SIL Kit binaries and Python library availability
  GET    /api/v1/silkit/vecu-mappings    — list vECU-to-network mappings
  POST   /api/v1/silkit/vecu-mappings    — create a mapping (auto-bridge when vECU starts)
  DELETE /api/v1/silkit/vecu-mappings/<id> — remove a mapping
"""

import uuid

from flask import Blueprint, request

from opensdv.protocols.silkit import (
    SilKitNotAvailable, VecuMapping, _load_libsilkit,
    find_adapter, find_registry, manager,
)

bp = Blueprint("silkit", __name__, url_prefix="/api/v1/silkit")

_vecu_mappings: dict[str, VecuMapping] = {}


@bp.get("/available")
def get_available():
    lib = _load_libsilkit()
    return {
        "registry": find_registry(),
        "adapter": find_adapter(),
        "available": bool(find_adapter()),
        "python_bindings": lib is not None,
    }, 200


@bp.get("/bridges")
def list_bridges():
    return {"bridges": manager.list()}, 200


@bp.post("/bridges")
def create_bridge():
    body = request.get_json(silent=True) or {}
    channel = body.get("channel")
    if not channel:
        return {"error": "channel is required"}, 400
    network = body.get("network", "CAN1")
    registry_uri = body.get("registry_uri")
    own_registry = body.get("own_registry")
    try:
        bridge = manager.create(
            channel=channel, network=network,
            registry_uri=registry_uri,
            own_registry=bool(own_registry) if own_registry is not None else None,
        )
    except (ValueError, RuntimeError) as exc:
        return {"error": str(exc)}, 409
    auto_start = body.get("start", False)
    if auto_start:
        try:
            bridge.start()
        except RuntimeError as exc:
            return bridge.describe() | {"start_error": str(exc)}, 201
    return bridge.describe(), 201


@bp.get("/bridges/<bridge_id>")
def get_bridge(bridge_id):
    try:
        return manager.get(bridge_id).describe(), 200
    except KeyError:
        return {"error": "bridge not found"}, 404


@bp.post("/bridges/<bridge_id>/start")
def start_bridge(bridge_id):
    try:
        bridge = manager.get(bridge_id)
    except KeyError:
        return {"error": "bridge not found"}, 404
    body = request.get_json(silent=True) or {}
    try:
        bridge.start(adapter_name=body.get("adapter_name", "opensdv-adapter"))
    except RuntimeError as exc:
        return {"error": str(exc)}, 409
    return bridge.describe(), 200


@bp.post("/bridges/<bridge_id>/stop")
def stop_bridge(bridge_id):
    try:
        bridge = manager.get(bridge_id)
    except KeyError:
        return {"error": "bridge not found"}, 404
    bridge.stop()
    return bridge.describe(), 200


@bp.delete("/bridges/<bridge_id>")
def delete_bridge(bridge_id):
    try:
        manager.delete(bridge_id)
    except KeyError:
        return {"error": "bridge not found"}, 404
    return {}, 204


@bp.post("/bridges/<bridge_id>/connect")
def connect_bridge(bridge_id):
    """Connect bridge to a specific SIL-Kit registry URI."""
    try:
        bridge = manager.get(bridge_id)
    except KeyError:
        return {"error": "bridge not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    registry_uri = (body.get("registry_uri") or "").strip()
    if not registry_uri:
        return {"error": "registry_uri required"}, 400
    bridge.registry_uri = registry_uri
    return bridge.describe(), 200


@bp.get("/bridges/<bridge_id>/status")
def bridge_status(bridge_id):
    """Get detailed status of a SIL-Kit bridge."""
    try:
        bridge = manager.get(bridge_id)
    except KeyError:
        return {"error": "bridge not found"}, 404
    return bridge.describe(), 200


# ---- vECU-to-network mappings -----------------------------------------------

@bp.get("/vecu-mappings")
def list_vecu_mappings():
    return {"mappings": [m.to_dict() for m in _vecu_mappings.values()]}, 200


@bp.post("/vecu-mappings")
def create_vecu_mapping():
    """Create a vECU-to-SIL-Kit-network mapping.

    Body: {vecu_id, channel, network, registry_uri?, auto_start?}
    When auto_start is true the bridge is created and started immediately (the vECU must already
    have a running SocketCAN channel assigned).  The mapping is remembered so tooling can
    enumerate and manage it independently of the raw bridge list.
    """
    body = request.get_json(silent=True) or {}
    vecu_id = body.get("vecu_id", "")
    channel = body.get("channel", "")
    network = body.get("network", "CAN1")
    if not vecu_id or not channel:
        return {"error": "vecu_id and channel are required"}, 400
    registry_uri = body.get("registry_uri")
    auto_start = bool(body.get("auto_start", False))
    mid = "vm_" + uuid.uuid4().hex[:8]
    mapping = VecuMapping(id=mid, vecu_id=vecu_id, channel=channel, network=network,
                          registry_uri=registry_uri or "", auto_start=auto_start)
    _vecu_mappings[mid] = mapping
    if auto_start:
        try:
            bridge = manager.create(channel=channel, network=network,
                                    registry_uri=registry_uri or None)
            bridge.start()
            mapping._bridge_id = bridge.id
        except (ValueError, RuntimeError) as exc:
            return {**mapping.to_dict(), "start_error": str(exc)}, 201
    return mapping.to_dict(), 201


@bp.delete("/vecu-mappings/<mapping_id>")
def delete_vecu_mapping(mapping_id):
    mapping = _vecu_mappings.pop(mapping_id, None)
    if mapping is None:
        return {"error": "mapping not found"}, 404
    if mapping._bridge_id:
        try:
            manager.delete(mapping._bridge_id)
        except KeyError:
            pass
    return {}, 204
