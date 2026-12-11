#!/usr/bin/env python3
"""arxml_demo.py — Zero-Hardware SDV Loop demo.

Loads CruiseControl_System.arxml, prints the signal flow, shows the
auto-generated SOME/IP config, then publishes live values from the QNX
ECU (or mock values if the ECU is offline) for 5 seconds.

Usage:
    python3 arxml_demo.py
"""
import os
import socket
import struct
import sys
import time
import threading
from pathlib import Path

# ── Add repo root to path ─────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from opensdv.arxml_extractor import ArxmlExtractor

ARXML_PATH = Path(__file__).parent.parent / "03_arxml" / "CruiseControl_System.arxml"

# QNX ECU coordinates (QEMU user-mode NAT)
DOIP_HOST = os.environ.get("QNX_ECU_HOST", "localhost")
DOIP_PORT = int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))

# SOME/IP publish target (loopback)
SOMEIP_HOST = "127.0.0.1"
SOMEIP_PORT = int(os.environ.get("QNX_ECU_SOMEIP_PORT", "30500"))

# ── DoIP helpers (self-contained, no imports from diaglib) ────────────────────
_DOIP_VER, _DOIP_INV = 0x02, 0xFD
_PT_ROUT_REQ, _PT_ROUT_RESP = 0x0005, 0x0006
_PT_DIAG, _PT_DIAG_ACK      = 0x8001, 0x8002
_TESTER, _ECU               = 0x0E80, 0x0001


def _doip_frame(ptype, payload=b""):
    return struct.pack(">BBHI", _DOIP_VER, _DOIP_INV, ptype, len(payload)) + payload


def _fetch_ecu_values():
    """Read DID 0x0101 (speed) and 0x0102 (CC state) from the QNX ECU.
    Returns (speed_kmh, cc_enabled, cc_active, cc_target) or None on failure."""
    try:
        sock = socket.create_connection((DOIP_HOST, DOIP_PORT), timeout=2.0)
        sock.settimeout(2.0)
        # Routing activation
        sock.sendall(_doip_frame(_PT_ROUT_REQ, struct.pack(">HB", _TESTER, 0x00) + b"\x00" * 4))
        hdr = sock.recv(8)
        ptype = struct.unpack(">H", hdr[2:4])[0]
        length = struct.unpack(">I", hdr[4:8])[0]
        if length:
            sock.recv(length)
        if ptype != _PT_ROUT_RESP:
            sock.close()
            return None

        def uds(req_hex):
            req = bytes.fromhex(req_hex)
            payload = struct.pack(">HH", _TESTER, _ECU) + req
            sock.sendall(_doip_frame(_PT_DIAG, payload))
            # flush ACK
            hdr = sock.recv(8)
            ln  = struct.unpack(">I", hdr[4:8])[0]
            if ln: sock.recv(ln)
            # actual response
            hdr = sock.recv(8)
            ln  = struct.unpack(">I", hdr[4:8])[0]
            body = sock.recv(ln) if ln else b""
            return body[4:]  # strip src/tgt addr

        r1 = uds("22 01 01".replace(" ", ""))
        r2 = uds("22 01 02".replace(" ", ""))
        sock.close()

        speed = 0
        cc_enabled = cc_active = False
        cc_target = 0

        if r1 and r1[0] == 0x62 and len(r1) >= 5:
            speed = struct.unpack(">H", r1[3:5])[0]
        if r2 and r2[0] == 0x62 and len(r2) >= 7:
            flags = r2[3]
            cc_enabled = bool(flags & 0x01)
            cc_active  = bool(flags & 0x02)
            cc_target  = struct.unpack(">H", r2[5:7])[0]

        return speed, cc_enabled, cc_active, cc_target
    except Exception:
        return None


def _someip_header(service, method, payload, session=1):
    return struct.pack(">HHIHHBBBB",
        service, method, 8 + len(payload), 0x0001, session,
        0x01, 0x01, 0x02, 0x00) + payload  # 0x02 = NOTIFICATION


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  openSDV — Zero-Hardware SDV Loop Demo")
    print("  ARXML → SOME/IP signal bridge via QNX ECU")
    print("=" * 60)
    print()

    e = ArxmlExtractor()
    e.load(str(ARXML_PATH) if ARXML_PATH.exists() else None)

    print(f"  Loaded: {ARXML_PATH.name if ARXML_PATH.exists() else '(fallback model)'}")
    print(f"  SWCs:   {len(e.swcs())}")
    print(f"  Signals:{len(e.signals())}")
    print()

    print("── Signal Flow ─────────────────────────────────────────────")
    for provider, sig, consumer in e.signal_flow():
        print(f"  {provider:22s} --[{sig}]--> {consumer}")
    print()

    cfg = e.to_someip_config()
    print("── SOME/IP Config (auto-generated from ARXML) ───────────────")
    print(f"  {'Signal':<24} {'Provider':<22} Service   Method  Type")
    print(f"  {'──────':<24} {'────────':<22} ────────  ──────  ────")
    for c in cfg:
        print(f"  {c['signal']:<24} {c['provider']:<22} 0x{c['service_id']:04X}    0x{c['method_id']:04X}  {c['data_type']}")
    print()

    # ── Fetch live values ────────────────────────────────────────────────────
    print("── Connecting to QNX ECU ────────────────────────────────────")
    vals = _fetch_ecu_values()
    if vals:
        speed, cc_enabled, cc_active, cc_target = vals
        print(f"  ECU online: speed={speed} km/h  cc_enabled={cc_enabled}  cc_active={cc_active}  cc_target={cc_target} km/h")
        live = True
    else:
        print(f"  ECU not reachable at {DOIP_HOST}:{DOIP_PORT} — using mock values")
        speed, cc_enabled, cc_active, cc_target = 80, False, False, 80
        live = False
    print()

    # ── Publish via SOME/IP for 5 seconds ────────────────────────────────────
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    published = 0
    start = time.monotonic()
    session = 1
    interval = 0.1   # 100 ms, matching the QNX ECU's own publish rate

    # Build a signal-name → live-value map
    def _signal_value(sig_name, dtype):
        if "Speed" in sig_name or "speed" in sig_name:
            v = speed
            return struct.pack(">H", v & 0xFFFF)
        if "Active" in sig_name:
            return struct.pack("B", 1 if cc_active else 0)
        if "Enabled" in sig_name:
            return struct.pack("B", 1 if cc_enabled else 0)
        if "State" in sig_name:
            return struct.pack("B", 1 if cc_active else 0)
        if "Target" in sig_name or "SetSpeed" in sig_name:
            return struct.pack(">H", cc_target & 0xFFFF)
        if "Brake" in sig_name:
            return struct.pack("B", 0)
        return struct.pack("B", 0)

    print(f"── Publishing SOME/IP notifications (5 s, {1/interval:.0f} Hz) ────────")
    try:
        while time.monotonic() - start < 5.0:
            for c in cfg:
                payload = _signal_value(c["signal"], c["data_type"])
                pkt = _someip_header(c["service_id"], c["method_id"], payload, session)
                sock.sendto(pkt, (SOMEIP_HOST, SOMEIP_PORT))
                published += 1
            session = (session % 0xFFFF) + 1
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()

    elapsed = time.monotonic() - start
    rate = published / elapsed if elapsed > 0 else 0
    source = "live QNX ECU" if live else "mock values"
    print(f"  Published {published} signal events in {elapsed:.1f} s  ({rate:.0f} events/s)  source: {source}")
    print()
    print("Demo complete. The SOME/IP packets above are identical to what a")
    print("real AUTOSAR SWC would publish — derived purely from the ARXML,")
    print("no Vector tools, no hardware, no commercial licenses.")


if __name__ == "__main__":
    main()
