"""Model Context Protocol server for the openSDV platform.

A thin, separate process: it is an HTTP client of the already-running openSDV REST API (the same way
opensdv/testkit.py is), and imports nothing from the Flask app. An MCP client (Claude Desktop, Claude
Code, ...) spawns it over stdio:

    python3 -m opensdv.mcp_server

Environment:
    OPENSDV_URL        base URL of the running platform (default http://127.0.0.1:9000)
    OPENSDV_MCP_TOKEN  bearer token of an openSDV user (from POST /api/v1/login). Sent as
                       `Authorization: Bearer ...` on every request. Most tools need the "tester" role,
                       project save/load needs "admin". Without it, the platform answers 401.

Each tool is a plain Python function that makes real REST calls and returns a concise text summary.
See MCP_SERVER.md at the repository root for the tool list and client configuration.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP

DEFAULT_URL = "http://127.0.0.1:9000"
TOKEN_ENV = "OPENSDV_MCP_TOKEN"
TRACE_MAX_FRAMES = 200
SIGNAL_MAX_ROWS = 200

mcp = FastMCP("opensdv")


class OpenSDVError(RuntimeError):
    """The platform answered with an error (or could not be reached)."""


def _base_url():
    return os.environ.get("OPENSDV_URL", DEFAULT_URL).rstrip("/")


def _call(method, path, body=None):
    """One REST call. Returns the decoded JSON body; raises OpenSDVError with the server's message."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    token = os.environ.get(TOKEN_ENV, "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(_base_url() + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read() or b"{}")
        except ValueError:
            payload = {}
        detail = payload.get("error") if isinstance(payload, dict) else None
        raise OpenSDVError(f"HTTP {e.code} from {method} {path}: {detail or e.reason}") from None
    except urllib.error.URLError as e:
        raise OpenSDVError(f"cannot reach the openSDV platform at {_base_url()} ({e.reason}); "
                           f"start it with `python3 -m opensdv serve`") from None


def _json_text(obj):
    return json.dumps(obj, indent=2, default=str)


# ---- vECUs ------------------------------------------------------------------
@mcp.tool()
def list_vecus() -> str:
    """List the virtual ECUs (vECUs) on the openSDV platform, with each one's id, name, platform (MCU or MPU),
    binary and state (running, stopped, error). Use this first to find a vECU's id before starting or stopping it."""
    vecus = _call("GET", "/api/v1/vecu")["vecus"]
    if not vecus:
        return "No vECUs are defined."
    lines = [f"{len(vecus)} vECU(s):"]
    for v in vecus:
        err = f" error={v['error']}" if v.get("error") else ""
        lines.append(f"- {v['name']} (id {v['id']}, {v['platform']}, binary {v.get('binary_id') or '-'}): "
                     f"{v['state']}{err}")
    return "\n".join(lines)


@mcp.tool()
def list_binaries() -> str:
    """List the uploaded firmware binaries (ELF and similar) that a vECU can be created from, with their ids."""
    bins = _call("GET", "/api/v1/binaries")["binaries"]
    if not bins:
        return "No binaries uploaded."
    return "\n".join(f"- {b.get('filename', b.get('name', '?'))} (id {b['id']})" for b in bins)


@mcp.tool()
def create_vecu(name: str, binary_id: str, platform: str = "MCU", auto_start: bool = False) -> str:
    """Create a virtual ECU from an uploaded binary. `binary_id` comes from list_binaries. `platform` is
    "MCU" (Renode-based microcontroller) or "MPU" (QEMU-based application processor). Does not start it;
    call start_vecu for that."""
    ecu = _call("POST", "/api/v1/vecu", {"name": name, "binary_id": binary_id, "platform": platform,
                                         "auto_start": auto_start})
    return f"Created vECU {ecu['name']} (id {ecu['id']}, {ecu['platform']}, state {ecu['state']})."


@mcp.tool()
def start_vecu(ecu_id: str) -> str:
    """Start a virtual ECU by id (from list_vecus). Boots the simulated firmware; may take tens of seconds
    for an MCU or MPU. Returns the state after the start request."""
    ecu = _call("POST", f"/api/v1/vecu/{urllib.parse.quote(ecu_id)}/start")
    return f"vECU {ecu['name']} is now {ecu['state']}."


@mcp.tool()
def stop_vecu(ecu_id: str) -> str:
    """Stop a running virtual ECU by id (from list_vecus)."""
    ecu = _call("POST", f"/api/v1/vecu/{urllib.parse.quote(ecu_id)}/stop")
    return f"vECU {ecu['name']} is now {ecu['state']}."


# ---- CAN nodes and bus ------------------------------------------------------
@mcp.tool()
def list_can_nodes() -> str:
    """List the simulated CAN nodes (transmitting ECUs on a CAN channel) with id, name, role, channel and status
    (running or stopped). Node ids are needed for start_can_node and stop_can_node."""
    data = _call("GET", "/api/v1/can/nodes")
    nodes = data["nodes"]
    if not nodes:
        return "No CAN nodes are defined."
    lines = [f"{len(nodes)} CAN node(s):"]
    for n in nodes:
        running = n.get("status", "?")
        eut = " [EUT]" if n.get("id") == data.get("eut_id") else ""
        lines.append(f"- {n['name']} (id {n['id']}, role {n.get('role', '?')}, channel {n.get('channel', '?')}): "
                     f"{running}{eut}")
    return "\n".join(lines)


@mcp.tool()
def create_can_node(name: str, channel: str = "vcan0", role: str = "ECU", auto_start: bool = False) -> str:
    """Create a simulated CAN node on a channel (default vcan0). The node transmits nothing until it is
    started; add periodic messages through the platform UI or REST API if needed."""
    node = _call("POST", "/api/v1/can/nodes", {"name": name, "channel": channel, "role": role,
                                               "auto_start": auto_start})
    return f"Created CAN node {node['name']} (id {node['id']}) on {channel}."


@mcp.tool()
def start_can_node(node_id: str) -> str:
    """Start a simulated CAN node by id (from list_can_nodes) so it begins transmitting its messages."""
    node = _call("POST", f"/api/v1/can/nodes/{urllib.parse.quote(node_id)}/start")
    return f"CAN node {node['name']} is {node.get('status', '?')}."


@mcp.tool()
def stop_can_node(node_id: str) -> str:
    """Stop a simulated CAN node by id (from list_can_nodes)."""
    node = _call("POST", f"/api/v1/can/nodes/{urllib.parse.quote(node_id)}/stop")
    return f"CAN node {node['name']} is {node.get('status', '?')}."


@mcp.tool()
def send_can_frame(can_id: int, data_hex: str, channel: str = "vcan0", fd: bool = False, brs: bool = False) -> str:
    """Send one raw CAN frame onto a bus channel. `can_id` is the numeric identifier (e.g. 768 for 0x300);
    `data_hex` is the payload as hex bytes with no spaces (e.g. "0102030405060708"). Set fd=true for CAN FD
    (brs for bit-rate switching). The frame is visible in read_can_trace afterwards."""
    body = {"id": can_id, "data": data_hex, "channel": channel, "fd": fd, "brs": brs}
    sent = _call("POST", "/api/v1/can/send", body)["sent"]
    return f"Sent frame 0x{sent['id']:03X} data {sent['data']} on {channel}{' (CAN FD)' if sent['fd'] else ''}."


@mcp.tool()
def read_can_trace(channel: str = "vcan0", filter: str = "", limit: int = 20) -> str:
    """Read the most recent frames seen on a CAN channel (newest last). `filter` is an optional trace
    expression, e.g. "id == 0x300" (see the CANoe trace filter syntax in the platform). `limit` is capped at
    200. Each row shows the time, id and data."""
    limit = max(1, min(int(limit), TRACE_MAX_FRAMES))
    query = urllib.parse.urlencode({"channel": channel, "filter": filter, "limit": limit})
    msgs = _call("GET", f"/api/v1/can/trace?{query}")["messages"]
    if not msgs:
        return f"No frames on {channel}" + (f" matching '{filter}'." if filter else ".")
    lines = [f"Last {len(msgs)} frame(s) on {channel}:"]
    for m in msgs:
        fd = " FD" if m.get("fd") else ""
        lines.append(f"- {m['time']:.3f}  {m['id_hex']}{fd}  [{len(m['data']) // 2}] {m['data']}")
    return "\n".join(lines)


@mcp.tool()
def read_can_signals(name_filter: str = "") -> str:
    """Read the current decoded signal values from the DBC databases loaded on the platform. Optional
    `name_filter` is a case-insensitive substring of the signal name (e.g. "RPM"). Returns at most 200 rows."""
    signals = _call("GET", "/api/v1/can/signals")["signals"]
    needle = name_filter.lower()
    rows = sorted((k, v) for k, v in signals.items() if needle in k.lower())
    if not rows:
        return "No matching signals" + (f" for '{name_filter}'." if name_filter else " (no DBC signals are live).")
    lines = [f"{len(rows)} signal(s):"]
    for name, s in rows[:SIGNAL_MAX_ROWS]:
        unit = f" {s['unit']}" if s.get("unit") else ""
        lines.append(f"- {name} = {s['value']}{unit}")
    if len(rows) > SIGNAL_MAX_ROWS:
        lines.append(f"... {len(rows) - SIGNAL_MAX_ROWS} more; narrow with name_filter.")
    return "\n".join(lines)


# ---- test units -------------------------------------------------------------
@mcp.tool()
def list_test_scripts() -> str:
    """List the test-unit and event scripts stored on the platform, with their ids. A test unit id is what
    run_test_unit takes."""
    scripts = _call("GET", "/api/v1/scripts")["scripts"]
    if not scripts:
        return "No scripts are stored on the platform."
    return "\n".join(f"- {s['name']} (id {s['id']})" for s in scripts)


@mcp.tool()
def run_test_unit(script_id: str, timeout_s: int = 300) -> str:
    """Run one test unit (a Python test script with assertions against the live bus and vECUs) and return
    its verdict with pass/fail/error counts and any failing checks. Blocks until the unit finishes or times
    out. Get ids from list_test_scripts."""
    run = _call("POST", f"/api/v1/testunits/{urllib.parse.quote(script_id)}/run", {"timeout_s": timeout_s})
    summary = run.get("summary", {})
    head = (f"{run.get('script', '?')}: {summary.get('verdict', 'error')} "
            f"({summary.get('pass', 0)} pass, {summary.get('fail', 0)} fail, {summary.get('error', 0)} error) "
            f"in {run.get('duration_s', '?')} s")
    lines = [head]
    if run.get("load_error"):
        lines.append(f"load error: {run['load_error']}")
    for r in run.get("results", []):
        if r.get("status") not in ("pass", "passed", None):
            lines.append(f"- {r.get('name', '?')}: {r.get('status')} {r.get('message', '')}".rstrip())
    return "\n".join(lines)


@mcp.tool()
def list_test_unit_runs() -> str:
    """List the most recent test-unit runs on this platform instance (newest last) with verdict and counts.
    Runs are kept in memory and reset when the platform restarts."""
    runs = _call("GET", "/api/v1/testunits/runs")["runs"]
    if not runs:
        return "No test-unit runs yet."
    lines = [f"{len(runs)} run(s):"]
    for r in runs:
        s = r.get("summary", {})
        lines.append(f"- {r.get('script', '?')}: {s.get('verdict', 'error')} "
                     f"({s.get('pass', 0)} pass, {s.get('fail', 0)} fail, {s.get('error', 0)} error)")
    return "\n".join(lines)


# ---- projects ---------------------------------------------------------------
@mcp.tool()
def list_saved_projects() -> str:
    """List the projects saved on the platform (file names). Use a file name with load_saved_project."""
    projects = _call("GET", "/api/v1/project/saved")["projects"]
    if not projects:
        return "No saved projects."
    return "\n".join(f"- {p if isinstance(p, str) else p.get('file', p)}" for p in projects)


@mcp.tool()
def save_project(name: str) -> str:
    """Save the current platform configuration (vECUs, CAN nodes, DBCs, scripts) as a named project on the
    platform. Returns the file name it was saved as."""
    saved = _call("POST", "/api/v1/project/save", {"name": name})
    return f"Saved project '{saved['name']}' as {saved['file']}."


@mcp.tool()
def load_saved_project(file_name: str, replace: bool = True) -> str:
    """Load a project saved on the platform (file name from list_saved_projects). With replace=true (default)
    the current configuration is replaced; with false the project is merged in. Running nodes and vECUs
    may be stopped by a replace."""
    q = "" if replace else "?replace=0"
    res = _call("POST", f"/api/v1/project/saved/{urllib.parse.quote(file_name)}/load{q}")["imported"]
    return (f"Loaded project '{res.get('name') or file_name}': {res.get('vecus', 0)} vECU(s), "
            f"{res.get('can_nodes', 0)} CAN node(s), {res.get('scripts', 0)} script(s).")


# ---- QNX SDP 8.0 ECU tools (direct DoIP/SOME/IP, bypass REST API) ----------
# SW-OS-001: the eight qnx_* tools are registered by the import below; opensdv/tests/test_requirements_os.py
# lists them through the live MCP instance.
# Imported here so the @mcp.tool() decorators in mcp_qnx.py fire against the
# already-constructed `mcp` instance above.
import opensdv.mcp_qnx      as _mcp_qnx       # noqa: F401, E402
import opensdv.mcp_vss      as _mcp_vss       # noqa: F401, E402
import opensdv.mcp_security  as _mcp_security  # noqa: F401, E402
import opensdv.mcp_arxml     as _mcp_arxml     # noqa: F401, E402


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    # `python -m opensdv.mcp_server` runs this file as __main__, which would build a second FastMCP
    # instance with no tools from the mcp_qnx/vss/security/arxml modules (they register on the importable
    # opensdv.mcp_server.mcp). Delegate to the importable module so every tool is served.
    from opensdv.mcp_server import main as _main
    _main()
