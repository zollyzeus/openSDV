"""MCP tools for ARXML signal-flow analysis and zero-hardware SDV loop demos.

Three tools registered into the shared FastMCP instance from mcp_server.py:

    arxml_load(path)        — load an ARXML file and return signal/SWC summary
    arxml_signal_flow()     — return the CruiseControl signal flow as a formatted table
    arxml_start_publisher() — publish ARXML-derived signals from QNX ECU via SOME/IP (10 s)

Imported via late-import in mcp_server.py so @mcp.tool() fires against the
already-constructed `mcp` instance.
"""
import os
import socket
import struct
import time

from mcp.server.fastmcp import FastMCP

try:
    from opensdv.mcp_server import mcp
except ImportError:
    mcp = FastMCP("opensdv-arxml")

from opensdv.arxml_extractor import ArxmlExtractor

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_ARXML = os.path.join(
    _REPO, "use_cases", "cruise_control", "03_arxml", "CruiseControl_System.arxml"
)

# ── DoIP helpers (self-contained) ─────────────────────────────────────────────
_DOIP_VER = 0x02; _DOIP_INV = 0xFD
_TESTER   = 0x0E80; _ECU = 0x0001
_PT_ROUT  = 0x0005; _PT_ROUT_R = 0x0006; _PT_DIAG = 0x8001; _PT_DIAG_A = 0x8002

def _doip_send(sock, ptype, payload=b""):
    sock.sendall(struct.pack(">BBHI", _DOIP_VER, _DOIP_INV, ptype, len(payload)) + payload)

def _doip_recv(sock):
    hdr = b"";
    while len(hdr) < 8: hdr += sock.recv(8 - len(hdr))
    ptype = struct.unpack(">H", hdr[2:4])[0]
    length = struct.unpack(">I", hdr[4:8])[0]
    body = b""
    while len(body) < length: body += sock.recv(length - len(body))
    return ptype, body

def _doip_read_did(host, port, did):
    try:
        sock = socket.create_connection((host, port), timeout=3)
        sock.settimeout(3)
        _doip_send(sock, _PT_ROUT, struct.pack(">HB", _TESTER, 0x00) + b"\x00" * 4)
        _doip_recv(sock)
        payload = struct.pack(">HH", _TESTER, _ECU) + bytes.fromhex(f"2201{did:04X}")
        _doip_send(sock, _PT_DIAG, payload)
        _, body = _doip_recv(sock)
        _, body = _doip_recv(sock)  # ACK then response
        sock.close()
        # body: src(2) dst(2) uds_data
        uds = body[4:] if len(body) > 4 else b""
        if uds and uds[0] == 0x62:
            return uds[3:]  # skip 0x62 + DID(2)
    except Exception:
        pass
    return None


# ── SOME/IP helpers ───────────────────────────────────────────────────────────
def _someip_notify(sock, addr, service_id, method_id, payload_bytes):
    MT_NOTIFICATION = 0x02
    pkt = struct.pack(">HHIHHBBBB",
                      service_id, method_id, 8 + len(payload_bytes),
                      0x0001, 0x0001, 0x01, 0x01, MT_NOTIFICATION, 0x00)
    sock.sendto(pkt + payload_bytes, addr)


# ── MCP tools ────────────────────────────────────────────────────────────────

@mcp.tool()
def arxml_load(path: str) -> str:
    """Load an AUTOSAR R4.x ARXML file and return a summary of its SWCs and signals.

    Args:
        path: Absolute path to the .arxml file. Use the CruiseControl example with
              path='default' to load the built-in demo ARXML.

    Returns a table of SWC names, their provided/required interfaces, and the
    auto-derived SOME/IP service IDs, so an LLM can understand the signal architecture
    without opening the XML directly.
    """
    arxml_path = _DEFAULT_ARXML if path in ("default", "", "demo") else path
    if not os.path.exists(arxml_path):
        return f"File not found: {arxml_path}"

    ex = ArxmlExtractor()
    ex.load(arxml_path)
    swcs = ex.swcs()
    signals = ex.signals()
    cfg = ex.to_someip_config()

    lines = [f"ARXML loaded: {os.path.basename(arxml_path)}",
             f"  {len(swcs)} SWC(s), {len(signals)} signal port(s), {len(cfg)} SOME/IP mappings",
             "",
             "SWCs:"]
    for s in swcs:
        provides = ", ".join(s.provides) or "—"
        requires = ", ".join(s.requires) or "—"
        lines.append(f"  {s.name:30s}  provides: {provides}")
        lines.append(f"  {'':30s}  requires: {requires}")

    lines += ["", "SOME/IP config (auto-derived):"]
    lines += ["  {:20s} {:12s} {:12s} {:10s}".format("Signal", "Service", "Method", "Type")]
    lines += ["  " + "-" * 56]
    for c in cfg:
        lines.append("  {:20s} 0x{:04X}       0x{:04X}       {}".format(
            c["signal"][:20], c["service_id"], c["method_id"], c["data_type"]))

    return "\n".join(lines)


@mcp.tool()
def arxml_signal_flow() -> str:
    """Return the CruiseControl ARXML signal flow as a provider → signal → consumer table.

    Shows which SWC provides each signal and which SWC(s) consume it, using the
    built-in CruiseControl_System.arxml. This is the AUTOSAR architecture decoded
    into a human-readable dependency map — no AUTOSAR tool needed.
    """
    if not os.path.exists(_DEFAULT_ARXML):
        return "CruiseControl ARXML not found. Run from the openSDV repo root."

    ex = ArxmlExtractor()
    ex.load(_DEFAULT_ARXML)
    flow = ex.signal_flow()
    cfg_map = {c["signal"]: c for c in ex.to_someip_config()}

    if not flow:
        return "No signal flow found in ARXML (may need richer SWC composition data)."

    lines = ["CruiseControl Signal Flow (from ARXML)", "=" * 60, ""]
    lines.append("{:28s} {:24s} {:20s}  {}".format("Provider SWC", "Signal", "Consumer SWC", "SOME/IP"))
    lines.append("-" * 90)
    for provider, signal, consumer in flow:
        cfg = cfg_map.get(signal)
        someip = f"0x{cfg['service_id']:04X}:0x{cfg['method_id']:04X}" if cfg else "—"
        lines.append("{:28s} {:24s} {:20s}  {}".format(
            provider[:28], signal[:24], consumer[:20], someip))

    lines += ["", f"Total: {len(flow)} signal flows across {len(ex.swcs())} SWCs"]
    return "\n".join(lines)


@mcp.tool()
def arxml_start_publisher() -> str:
    """Publish ARXML-derived signals from the QNX ECU via SOME/IP for 10 seconds.

    Reads live DID values from the QNX ECU (DoIP TCP localhost:13400), maps them to
    ARXML-defined SOME/IP service IDs, and broadcasts UDP notifications for 10 seconds.
    Returns a summary of events published per signal.

    If the QNX ECU is not reachable, publishes mock values to demonstrate the
    ARXML→SOME/IP translation without a live ECU.
    """
    host = os.environ.get("QNX_ECU_HOST", "localhost")
    doip_port = int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))
    someip_port = int(os.environ.get("QNX_ECU_SOMEIP_PORT", "30500"))

    ex = ArxmlExtractor()
    ex.load(_DEFAULT_ARXML)
    cfg = ex.to_someip_config()
    if not cfg:
        return "No SOME/IP config derived from ARXML."

    # Read live values from QNX ECU
    speed_raw = _doip_read_did(host, doip_port, 0x0101)
    cc_raw    = _doip_read_did(host, doip_port, 0x0102)
    live = speed_raw is not None

    speed_val = int.from_bytes(speed_raw, "big") if speed_raw and len(speed_raw) >= 2 else 80
    cc_active = bool(cc_raw[0] & 0x01) if cc_raw else False
    cc_target = int.from_bytes(cc_raw[2:4], "big") if cc_raw and len(cc_raw) >= 4 else 80

    # Map ARXML signals to live values
    signal_values = {
        "CCActive":   bytes([int(cc_active)]),
        "CC_SetSpeed": struct.pack(">H", cc_target),
        "CC_State":   bytes([0x01 if cc_active else 0x00]),
        "VehicleSpeed": struct.pack(">H", speed_val),
        "ActualSpeed":  struct.pack(">H", speed_val),
    }

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    addr = (host, someip_port)
    counts = {c["signal"]: 0 for c in cfg}
    start = time.monotonic()
    total = 0
    while time.monotonic() - start < 10.0:
        for c in cfg:
            payload = signal_values.get(c["signal"], b"\x00\x00")
            _someip_notify(sock, addr, c["service_id"], c["method_id"], payload)
            counts[c["signal"]] += 1
            total += 1
        time.sleep(0.1)
    sock.close()

    source = "live QNX ECU" if live else "mock values (ECU offline)"
    lines = [f"ARXML SOME/IP publisher — 10 s run, source: {source}",
             f"  Total events: {total}  |  Rate: {total/10:.0f} evt/s",
             "",
             "Events per signal:"]
    for signal, count in counts.items():
        cfg_entry = next((c for c in cfg if c["signal"] == signal), None)
        someip = f"0x{cfg_entry['service_id']:04X}:0x{cfg_entry['method_id']:04X}" if cfg_entry else "—"
        lines.append(f"  {signal:20s}  {someip}  {count} events")
    return "\n".join(lines)
