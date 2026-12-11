"""VSS Signal Gateway Demo — COVESA VSS 4.0 → QNX SDP 8.0 CruiseControl ECU.

Demonstrates reading vehicle signals via standardised VSS paths instead of raw
UDS DIDs, and re-publishing them as SOME/IP notifications.

Usage:
    python3 vss_demo.py                    # one snapshot + 5-second poll loop
    python3 vss_demo.py --catalog-only     # show catalog without connecting
"""
import argparse
import socket
import struct
import sys
import time

sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "../../.."))

from opensdv.vss_gateway import VssGateway, VssSignalCatalog

# SOME/IP constants for re-publishing VSS values
_SI_HOST    = "127.0.0.1"
_SI_PORT    = 30600          # local re-publisher port (not the ECU's port)
_SI_SVC_VSS = 0x0CC0
_SI_METH_SPEED  = 0x0001
_SI_METH_CC     = 0x0002


def _si_header(svc, method, payload):
    return struct.pack(">HHIHHBBBB",
                       svc, method, 8 + len(payload),
                       0x0001, 0x0001,
                       0x01, 0x01, 0x02, 0x00) + payload


def _print_catalog(catalog: VssSignalCatalog):
    print("COVESA VSS 4.0 — CruiseControl Signal Catalog")
    print("─" * 62)
    for s in catalog.signals():
        did = f"DID 0x{s.uds_did:04X}" if s.uds_did else "not mapped"
        print(f"  {s.path:<48}  {s.datatype:<8}  {s.unit:<6}  [{did}]")
        print(f"    {s.description}")
    print()


def _print_snapshot(rows: list[dict]):
    print("Vehicle Signal Snapshot (COVESA VSS 4.0)")
    print("─" * 62)
    any_live = any(r.get("value") is not None for r in rows)
    if not any_live:
        print("⚠  ECU not reachable — showing catalog with null values")
        print()
    for r in rows:
        v = r["value"]
        unit = r.get("unit", "")
        val_str = f"{v} {unit}".strip() if v is not None else "null"
        did_ref = ""
        # find DID hint from catalog
        path = r["path"]
        note = r.get("error", "")
        note_str = f"  ← {note}" if note and v is None else ""
        print(f"  {path:<48}  {val_str}{note_str}")
    print()


def _publish_someip(rows: list[dict]):
    """Publish one round of VSS values as SOME/IP UDP notifications."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for r in rows:
        v = r.get("value")
        if v is None:
            continue
        path = r["path"]
        try:
            if path == "Vehicle.Speed":
                payload = struct.pack(">H", int(v))
                sock.sendto(_si_header(_SI_SVC_VSS, _SI_METH_SPEED, payload),
                            (_SI_HOST, _SI_PORT))
            elif "CruiseControl" in path:
                payload = struct.pack(">B", 1 if v else 0)
                sock.sendto(_si_header(_SI_SVC_VSS, _SI_METH_CC, payload),
                            (_SI_HOST, _SI_PORT))
        except OSError:
            pass
    sock.close()


def main():
    parser = argparse.ArgumentParser(description="VSS Gateway demo")
    parser.add_argument("--catalog-only", action="store_true")
    parser.add_argument("--poll-secs", type=float, default=5.0,
                        help="Duration of SOME/IP polling loop (default 5 s)")
    args = parser.parse_args()

    catalog = VssSignalCatalog()
    catalog.load()

    if args.catalog_only:
        _print_catalog(catalog)
        return

    gw = VssGateway(catalog=catalog)

    # Initial snapshot
    rows = gw.read_all()
    _print_snapshot(rows)

    # Polling + SOME/IP re-publish loop
    print(f"Polling for {args.poll_secs:.0f}s and re-publishing via SOME/IP UDP :{_SI_PORT} ...")
    deadline = time.monotonic() + args.poll_secs
    tick = 0
    while time.monotonic() < deadline:
        rows = gw.read_all()
        _publish_someip(rows)
        speed = next((r["value"] for r in rows if r["path"] == "Vehicle.Speed"), None)
        active = next((r["value"] for r in rows if "IsActive" in r["path"]), None)
        tick += 1
        if tick % 5 == 0:
            print(f"  [{tick:3d}] Vehicle.Speed={speed}  CC.IsActive={active}")
        time.sleep(0.1)

    print("Done.")


if __name__ == "__main__":
    main()
