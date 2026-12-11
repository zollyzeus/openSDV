"""REST handlers backed by the services layer. Installed over the legacy demo endpoints."""
from flask import request

from opensdv.runtime import log
from opensdv.runtime import registry
from opensdv.runtime import trace


def nodes_handler():
    if request.method == "GET":
        return {"nodes": {n.id: n.to_dict() for n in registry.nodes.values()}}, 200
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        try:
            node = registry.create(body.get("name", "ECU"), body.get("tx_messages"), body.get("role", "ECU"))
        except (ValueError, KeyError, TypeError) as e:
            return {"error": str(e)}, 400
        return {"id": node.id, "node": node.to_dict()}, 201
    node_id = request.args.get("id")
    if not registry.delete(node_id):
        return {"error": "unknown node"}, 404
    return {"deleted": node_id}, 200


def sim_start():
    registry.start_all()
    trace.start()
    log.add("Simulation started", source="can")
    return {"status": "started", "nodes": list(registry.nodes)}, 200


def sim_stop():
    registry.stop_all()
    log.add("Simulation stopped", source="can")
    return {"status": "stopped"}, 200


def sim_status():
    return {"running": any(n.status == "running" for n in registry.nodes.values()),
            "nodes": {n.id: n.status for n in registry.nodes.values()},
            "msg_count": len(trace.frames), "channel": trace.channel}, 200


def trace_handler():
    limit = request.args.get("limit", 100, type=int)
    return {"messages": trace.tail(limit)}, 200


def register(app):
    """Routes that predate the versioned API; kept so older clients keep working."""
    def health():
        from opensdv.runtime import startup_problems
        from opensdv.core.channels import describe_tap_network
        from opensdv.web.api_platform import manager
        from opensdv.web.api_protocols import _odx, _uds
        tap_status = describe_tap_network()
        ecus = list(manager.ecus.values())
        xcp_connected = [e.id for e in ecus if e.xcp_master is not None]
        stim_tasks = sum(len(e.xcp_stim_tasks) for e in ecus)
        subsystems = {
            "vecu": {"count": len(ecus), "ids": [e.id for e in ecus]},
            "xcp": {"connected": len(xcp_connected), "stim_tasks": stim_tasks,
                    "connected_ids": xcp_connected},
            "odx": {"databases": len(_odx), "ids": list(_odx)},
            "uds": {"servers": len(_uds)},
            "network": {"tap_available": len(tap_status["taps"]) > 0,
                        "bridge_available": tap_status["bridge_present"],
                        "tap_devices": tap_status["taps"]},
        }
        return {"status": "ok", "bus": "ok" if not startup_problems else "unavailable",
                "problems": startup_problems, "subsystems": subsystems,
                "network": subsystems["network"]}, 200

    app.add_url_rule("/health", "health", health)
    app.add_url_rule("/nodes", "nodes", nodes_handler, methods=["GET", "POST", "DELETE"])
    app.add_url_rule("/sim/start", "sim_start", sim_start, methods=["POST"])
    app.add_url_rule("/sim/stop", "sim_stop", sim_stop, methods=["POST"])
    app.add_url_rule("/sim/status", "sim_status", sim_status, methods=["GET"])
    app.add_url_rule("/trace", "trace", trace_handler, methods=["GET"])
