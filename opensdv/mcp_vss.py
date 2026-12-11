"""MCP tools for COVESA VSS signal access via the QNX SDP 8.0 CruiseControl ECU.

Extends the openSDV MCP server with VSS-aware tools so an LLM can query the
vehicle signal catalog by human-readable path names rather than raw DIDs:

    vss_catalog()            — list all signals and their openSDV DID/SOME-IP mappings
    vss_snapshot()           — read all mapped signals from the live QNX ECU
    vss_read(path)           — read one signal by its VSS path (e.g. "Vehicle.Speed")

Registered into the shared FastMCP instance via late import from mcp_server.py.
"""
import os

from mcp.server.fastmcp import FastMCP

try:
    from opensdv.mcp_server import mcp
except ImportError:
    mcp = FastMCP("opensdv-vss")

from opensdv.vss_gateway import VssGateway, VssSignalCatalog


def _gw() -> VssGateway:
    host = os.environ.get("QNX_ECU_HOST", "localhost")
    doip = int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))
    siport = int(os.environ.get("QNX_ECU_SOMEIP_PORT", "30500"))
    return VssGateway(host=host, doip_port=doip, someip_port=siport)


@mcp.tool()
def vss_catalog() -> str:
    """List all vehicle signals in the openSDV built-in COVESA VSS 4.0 catalog
    for the CruiseControl ECU, with their UDS DID and SOME/IP mappings.
    Use this to discover available signal paths before calling vss_read or vss_snapshot."""
    cat = VssSignalCatalog()
    cat.load()
    lines = ["COVESA VSS 4.0 — CruiseControl signal catalog", "─" * 60]
    for sig in cat.signals():
        did = f"DID 0x{sig.uds_did:04X}" if sig.uds_did else "not mapped"
        si = (f"SOME/IP svc=0x{sig.someip_service:04X} mth=0x{sig.someip_method:04X}"
              if sig.someip_service else "")
        transport = f"{did}  {si}".strip()
        lines.append(f"  {sig.path:<45} {sig.datatype:<8}  {sig.unit:<6}  [{transport}]")
        lines.append(f"    {sig.description}")
    lines.append(f"\n{len(cat.signals())} signals total")
    return "\n".join(lines)


@mcp.tool()
def vss_snapshot() -> str:
    """Read all COVESA VSS-mapped vehicle signals from the live QNX SDP 8.0
    CruiseControl ECU and return a formatted snapshot table.
    If the ECU is unreachable, the catalog is shown with null values."""
    rows = _gw().read_all()
    lines = ["Vehicle Signal Snapshot — COVESA VSS 4.0", "─" * 60]
    any_live = any(r.get("value") is not None for r in rows)
    if not any_live:
        lines.append("⚠  ECU unreachable — showing catalog with null values")
        lines.append("")
    for r in rows:
        v = r["value"]
        unit = r.get("unit", "")
        val_str = f"{v} {unit}".strip() if v is not None else "—"
        err = r.get("error", "")
        note = f"  ({err})" if err and v is None else ""
        lines.append(f"  {r['path']:<45}  {val_str}{note}")
    return "\n".join(lines)


@mcp.tool()
def vss_read(path: str) -> str:
    """Read a single vehicle signal by its COVESA VSS path, e.g. 'Vehicle.Speed'
    or 'Vehicle.ADAS.CruiseControl.IsActive'. Returns the current value from
    the live QNX ECU or an error if the ECU is unreachable or the path is unknown.

    Available paths: Vehicle.Speed, Vehicle.ADAS.CruiseControl.IsActive,
    Vehicle.ADAS.CruiseControl.IsEnabled, Vehicle.ADAS.CruiseControl.SpeedSet,
    Vehicle.TravelledDistance (not mapped)."""
    r = _gw().read(path)
    v = r.get("value")
    unit = r.get("unit", "")
    if err := r.get("error"):
        return f"{path}: ERROR — {err}"
    if v is None:
        return f"{path}: null (no transport mapping)"
    src = r.get("source", "?")
    ts = r.get("timestamp_ms", 0)
    return f"{path}: {v} {unit}  [source={src}, ts={ts}ms]".strip()
