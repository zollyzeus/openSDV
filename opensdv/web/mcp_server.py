"""Model Context Protocol (MCP) tool server for openSDV.

Exposes platform state as MCP tools that LLM agents can call directly.

Tools (Round 109):
  get_signals        — snapshot of all decoded signal values
  get_faults         — current active faults
  get_alerts         — active alert rules
  get_dtcs           — current DTC observations
  get_audit_log      — recent audit entries
  get_dbc_messages   — messages from a DBC database
  get_nodes          — all configured CAN nodes
  get_system_status  — platform health summary

Tools (Round 110):
  start_recording    — start a named recording session
  stop_recording     — stop a named recording session
  get_recording      — get recording session status / data
  add_routing_rule   — add a CAN routing rule
  list_routing_rules — list routing rules
  get_trace          — get recent trace frames
"""
from flask import Blueprint, request

from opensdv.auth import require_role

bp = Blueprint("mcp_api", __name__, url_prefix="/api/v1/mcp")


def _json():
    return request.get_json(silent=True) or {}


# ── Tool catalogue ─────────────────────────────────────────────────────────────

_TOOLS = [
    {
        "name": "get_signals",
        "description": "Get a snapshot of all currently decoded CAN signal values.",
        "inputSchema": {"type": "object", "properties": {
            "names": {"type": "array", "items": {"type": "string"},
                      "description": "Optional list of signal names to filter. Omit for all."}
        }},
    },
    {
        "name": "get_faults",
        "description": "Get the list of currently active fault injections.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_alerts",
        "description": "Get all configured alert rules and their trigger counts.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_dtcs",
        "description": "Get currently observed Diagnostic Trouble Codes (DTCs).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_audit_log",
        "description": "Get recent audit log entries.",
        "inputSchema": {"type": "object", "properties": {
            "limit": {"type": "integer", "default": 20},
            "action": {"type": "string", "description": "Filter by action type."},
        }},
    },
    {
        "name": "get_dbc_messages",
        "description": "List messages from a DBC database by ID.",
        "inputSchema": {"type": "object", "properties": {
            "dbc_id": {"type": "string", "description": "DBC database ID."},
        }, "required": ["dbc_id"]},
    },
    {
        "name": "get_nodes",
        "description": "List all configured CAN nodes and their states.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_system_status",
        "description": "Get a summary of the openSDV platform health and runtime state.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "start_recording",
        "description": "Start a named signal recording session.",
        "inputSchema": {"type": "object", "properties": {
            "name": {"type": "string", "description": "Recording session label."},
            "signals": {"type": "array", "items": {"type": "string"},
                        "description": "Signal names to record. Omit for all."},
        }, "required": ["name"]},
    },
    {
        "name": "stop_recording",
        "description": "Stop a named signal recording session.",
        "inputSchema": {"type": "object", "properties": {
            "session_id": {"type": "string", "description": "Session ID returned by start_recording."},
        }, "required": ["session_id"]},
    },
    {
        "name": "get_recording",
        "description": "Get recording session status and data.",
        "inputSchema": {"type": "object", "properties": {
            "session_id": {"type": "string"},
            "format": {"type": "string", "enum": ["status", "csv", "json"], "default": "status"},
        }, "required": ["session_id"]},
    },
    {
        "name": "add_routing_rule",
        "description": "Add a CAN routing rule (forward frames between channels).",
        "inputSchema": {"type": "object", "properties": {
            "src_channel": {"type": "string"},
            "dst_channel": {"type": "string"},
            "can_id": {"type": "integer", "description": "CAN ID to match. Omit to match all."},
        }, "required": ["src_channel", "dst_channel"]},
    },
    {
        "name": "list_routing_rules",
        "description": "List all active CAN routing rules.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_trace",
        "description": "Get recent CAN bus trace frames.",
        "inputSchema": {"type": "object", "properties": {
            "limit": {"type": "integer", "default": 50},
            "filter": {"type": "string", "description": "Optional trace filter expression."},
        }},
    },
]


@bp.get("/tools")
@require_role("viewer")
def list_tools():
    """MCP tool catalogue."""
    return {"tools": _TOOLS, "count": len(_TOOLS)}, 200


@bp.post("/tools/<tool_name>")
@require_role("viewer")
def call_tool(tool_name):
    """Invoke a named MCP tool with the given input."""
    if not any(t["name"] == tool_name for t in _TOOLS):
        return {"error": f"unknown tool {tool_name!r}", "available": [t["name"] for t in _TOOLS]}, 404
    params = _json()
    try:
        result = _dispatch(tool_name, params)
    except Exception as e:
        return {"error": str(e), "tool": tool_name}, 500
    return {"tool": tool_name, "result": result}, 200


def _dispatch(name, params):
    from opensdv.runtime import signals, alerts, dtc_tracker, audit, routing_store
    from opensdv.runtime import dbcs, registry, recording_sessions as rec_sessions
    from opensdv.runtime import trace

    if name == "get_signals":
        snap = signals.snapshot()
        wanted = params.get("names")
        if wanted:
            snap = {k: v for k, v in snap.items() if k in wanted}
        return {"signals": snap, "count": len(snap)}

    if name == "get_faults":
        from opensdv.runtime import stimuli as stim
        return {"faults": stim.list_all() if hasattr(stim, "list_all") else []}

    if name == "get_alerts":
        return {"alerts": alerts.export_rules(), "count": len(alerts.export_rules())}

    if name == "get_dtcs":
        return {"dtcs": dtc_tracker.list_active()}

    if name == "get_audit_log":
        limit = int(params.get("limit", 20))
        action = params.get("action")
        entries = audit.query(limit=limit, action=action)
        return {"entries": entries, "count": len(entries)}

    if name == "get_dbc_messages":
        msgs = dbcs.messages(params.get("dbc_id", ""))
        if msgs is None:
            raise KeyError(f"unknown DBC {params.get('dbc_id')!r}")
        return {"messages": msgs, "count": len(msgs)}

    if name == "get_nodes":
        nodes = registry.list_all() if hasattr(registry, "list_all") else []
        return {"nodes": nodes, "count": len(nodes)}

    if name == "get_system_status":
        from opensdv.runtime import log as evlog
        from opensdv.core.channels import present_can_interfaces
        return {"channels": list(present_can_interfaces()),
                "signals": signals.count() if hasattr(signals, "count") else len(signals.snapshot()),
                "alerts_configured": len(alerts.export_rules()),
                "recent_log": evlog.query(limit=5)}

    if name == "start_recording":
        desc = rec_sessions.create(params.get("name", "mcp"), params.get("signals"))
        return {"session": desc}

    if name == "stop_recording":
        sid = params["session_id"]
        if not rec_sessions.stop(sid):
            raise KeyError(f"unknown session {sid!r}")
        return {"stopped": sid}

    if name == "get_recording":
        sid = params["session_id"]
        fmt = params.get("format", "status")
        sess = rec_sessions.get(sid)
        if sess is None:
            raise KeyError(f"unknown session {sid!r}")
        if fmt == "csv":
            return {"csv": rec_sessions.to_csv(sid)}
        if fmt == "json":
            import json
            return {"data": json.loads(rec_sessions.to_json(sid) or "{}")}
        return {"session": rec_sessions._describe(sess)}

    if name == "add_routing_rule":
        rule = {"src_channel": params["src_channel"], "dst_channel": params["dst_channel"]}
        if "can_id" in params:
            rule["can_id"] = params["can_id"]
        routing_store.add(rule)
        return {"added": rule}

    if name == "list_routing_rules":
        return {"rules": routing_store.list_all()}

    if name == "get_trace":
        limit = int(params.get("limit", 50))
        frames = trace.tail(limit=limit)
        if params.get("filter"):
            from opensdv.core import tracefilter as tf
            pred = tf.compile_expr(params["filter"])
            frames = [f for f in frames if pred(f)]
        return {"frames": frames, "count": len(frames)}

    raise ValueError(f"unhandled tool {name!r}")
