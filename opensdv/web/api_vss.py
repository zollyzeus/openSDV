"""REST API — COVESA VSS Vehicle Signal gateway.

Endpoints:
    GET /api/v1/vss/snapshot          — full hardware-agnostic vehicle snapshot
    GET /api/v1/vss/<path>            — single VSS signal (dots allowed)
    GET /api/v1/vss/catalog           — list all known VSS paths + metadata

Aggregates from all 4 live domains (ADAS DoIP, Cockpit SOME/IP, Body SOME/IP,
Powertrain SOME/IP) via VssAggregator, making the underlying ECU addresses
transparent to callers — this is the SDV vehicle API layer.
"""
from __future__ import annotations

import os
import time

from flask import Blueprint, jsonify, request

from opensdv.vss_gateway import VssAggregator, VssSignalCatalog

bp = Blueprint("api_vss", __name__, url_prefix="/api/v1/vss")

# ── Aggregator singleton — created lazily, one per process ───────────────────
_aggregator: VssAggregator | None = None


def _get_aggregator() -> VssAggregator:
    global _aggregator
    if _aggregator is None:
        _aggregator = VssAggregator(
            host=os.environ.get("QNX_ECU_HOST", "localhost"),
            doip_port=int(os.environ.get("QNX_DOIP_PORT", "13400")),
            someip_timeout=float(os.environ.get("VSS_SOMEIP_TIMEOUT", "1.5")),
        )
    return _aggregator


@bp.get("/snapshot")
def vss_snapshot():
    """Return all VSS signals from all live SDV domains.

    Example response::

        {
          "snapshot": {
            "Vehicle.Speed": 85,
            "Vehicle.ADAS.CruiseControl.IsActive": true,
            "Vehicle.Powertrain.TractionBattery.StateOfCharge.Current": 72,
            "Vehicle.Cabin.HVAC.Station.Row1.Left.Temperature": 22,
            ...
          },
          "sources": ["uds", "someip:0x0001", "someip:0x0003", "someip:0x0006"],
          "timestamp_ms": 1733500800000,
          "domain_count": 4
        }
    """
    agg = _get_aggregator()
    rows = agg.read_all()
    ts   = int(time.time() * 1000)

    snapshot: dict = {}
    sources: set  = set()
    for r in rows:
        snapshot[r["path"]] = r["value"]
        if r.get("source"):
            sources.add(r["source"])

    return jsonify({
        "snapshot":     snapshot,
        "sources":      sorted(sources),
        "timestamp_ms": ts,
        "domain_count": len(sources),
    })


@bp.get("/catalog")
def vss_catalog():
    """List all VSS paths in the catalog with metadata."""
    cat  = VssSignalCatalog()
    cat.load()
    return jsonify({
        "signals": [
            {
                "path":        s.path,
                "description": s.description,
                "unit":        s.unit,
                "datatype":    s.datatype,
                "transport":   (
                    f"someip:0x{s.someip_service:04X}:0x{s.someip_method:04X}@{s.someip_port}"
                    if s.someip_service else
                    (f"uds:did=0x{s.uds_did:04X}" if s.uds_did else "none")
                ),
            }
            for s in cat.signals()
        ],
        "count": len(cat.signals()),
    })


@bp.get("/<path:vss_path>")
def vss_read_one(vss_path: str):
    """Read a single VSS signal by its dot-path.

    Example::

        GET /api/v1/vss/Vehicle.Speed
        → {"path": "Vehicle.Speed", "value": 85, "unit": "km/h",
           "source": "someip:0x0001:0x8001", "timestamp_ms": ...}

        GET /api/v1/vss/Vehicle.Powertrain.TractionBattery.StateOfCharge.Current
        → {"path": "...", "value": 72, "unit": "%", "source": "someip:0x0006", ...}
    """
    agg    = _get_aggregator()
    result = agg.read(vss_path)

    if result.get("error") == "not in catalog":
        return jsonify(result), 404

    return jsonify(result)
