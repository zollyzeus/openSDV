"""FIBEX import REST API: upload a FIBEX 4.1.2 CAN description, then run one ECU's output frames as a node
or start a FlexRay cluster derived from the FIBEX cluster description."""
import uuid

from flask import Blueprint, request

from opensdv.core import fibex as fibex_mod
from opensdv.runtime import channels, log, registry

bp = Blueprint("fibex_api", __name__, url_prefix="/api/v1")
_fibexes = {}
_flexray_clusters = {}   # id -> FlexRayCluster instance
DEFAULT_CHANNEL = "vcan0"


@bp.post("/fibex")
def upload_fibex():
    f = request.files.get("file")
    if f is None:
        return {"error": "missing 'file'"}, 400
    try:
        parsed = fibex_mod.parse(f.read().decode("utf-8", errors="strict"))
    except (ValueError, UnicodeDecodeError) as e:
        return {"error": f"cannot read FIBEX: {e}"}, 400
    problems = fibex_mod.validate(parsed)
    if problems:
        return {"error": "FIBEX is invalid or uses unsupported elements", "problems": problems}, 400
    fid = uuid.uuid4().hex[:8]
    _fibexes[fid] = parsed
    log.add(f"FIBEX loaded: {f.filename} ({len(parsed.frames)} CAN frames)", source="fibex")
    return {"id": fid, **parsed.summary()}, 201


@bp.post("/fibex/<fid>/nodes")
def fibex_nodes(fid):
    """One CAN node that transmits the frames this ECU outputs (per its OUTPUT-PORTs). Input-only frames
    are not sent. Start it from the node table."""
    parsed = _fibexes.get(fid)
    if parsed is None:
        return {"error": "unknown FIBEX"}, 404
    body = request.get_json(silent=True) or {}
    ecu = body.get("ecu")
    channel = body.get("channel") or DEFAULT_CHANNEL
    period_ms = body.get("period_ms", 100)
    try:
        specs = fibex_mod.tx_messages(parsed, ecu, period_ms=period_ms)
        if not specs:
            return {"error": f"ECU {ecu} outputs no frames"}, 400
        channels.get(channel)
        node = registry.create(f"FIBEX {ecu} ({len(specs)} frames)", specs, "ECU", channel=channel)
    except (KeyError, ValueError) as e:
        return {"error": str(e)}, 400
    node.start()
    log.add(f"FIBEX node for {ecu} started on {channel}", source="fibex")
    return node.to_dict(), 201


@bp.post("/fibex/<fid>/flexray-node")
def fibex_flexray_node(fid):
    """Start a FlexRay cluster derived from a FIBEX FlexRay cluster description.

    Body: {cluster_id, channel, [max_dynamic_slots]}. cluster_id must name a FLEXRAY-CLUSTER in the
    uploaded FIBEX. The cluster's static slots and dynamic minislots are populated with zero payloads
    at their specified byte lengths. Returns the cluster summary.
    """
    parsed = _fibexes.get(fid)
    if parsed is None:
        return {"error": "unknown FIBEX"}, 404
    body = request.get_json(silent=True) or {}
    cluster_id = body.get("cluster_id")
    channel = body.get("channel") or DEFAULT_CHANNEL
    max_dynamic_slots = body.get("max_dynamic_slots")
    if not cluster_id:
        available = list(parsed.flexray_clusters)
        return {"error": "cluster_id is required", "available": available}, 400
    try:
        config = fibex_mod.flexray_cluster_config(parsed, cluster_id)
    except KeyError as e:
        return {"error": str(e), "available": list(parsed.flexray_clusters)}, 404
    if config["cycle_ms"] is None or config["minislot_ms"] is None:
        return {"error": f"cluster {cluster_id!r} is missing CYCLE-DURATION or MINISLOT-LENGTH"}, 400
    try:
        from opensdv.protocols.schedules import FlexRayCluster
        channels.get(channel)
        kwargs = {**config, "max_dynamic_slots": max_dynamic_slots}
        if max_dynamic_slots is None:
            del kwargs["max_dynamic_slots"]
        cluster = FlexRayCluster(channel, **kwargs)
        cluster.start()
    except (ValueError, KeyError, OSError) as e:
        return {"error": str(e)}, 400
    cid = uuid.uuid4().hex[:8]
    _flexray_clusters[cid] = cluster
    log.add(f"FIBEX FlexRay cluster {cluster_id} started on {channel} "
            f"({len(config['slots'])} static, {len(config['dynamic_slots'])} dynamic)", source="fibex")
    return {"id": cid, "cluster_id": cluster_id, "channel": channel,
            "cycle_ms": config["cycle_ms"], "minislot_ms": config["minislot_ms"],
            "static_slots": len(config["slots"]),
            "dynamic_slots": config["dynamic_slots"]}, 201


@bp.delete("/fibex/flexray-nodes/<cid>")
def stop_fibex_flexray_node(cid):
    """Stop a running FIBEX-derived FlexRay cluster."""
    cluster = _flexray_clusters.pop(cid, None)
    if cluster is None:
        return {"error": "unknown FlexRay cluster"}, 404
    cluster.stop()
    log.add(f"FIBEX FlexRay cluster {cid} stopped", source="fibex")
    return {}, 204
