"""Diagnostic database loader: a JSON-based "ODX-lite" format for openSDV.

The DiagDB format describes the ECU's diagnostic interface in a machine-readable
JSON file. It is a simplified alternative to ODX/PDX for use cases that do not
require the full ISO 22901 schema.

Format::

    {
      "name": "ExampleECU",
      "dids": [
        {"id": "0xF190", "name": "VIN",        "length": 17, "encoding": "ascii"},
        {"id": "0xF18C", "name": "SerialNumber","length":  7, "encoding": "ascii"}
      ],
      "dtcs": [
        {"code": "0xC04387", "name": "EngineOverTemp",  "description": "Engine over-temperature detected"},
        {"code": "0xC04388", "name": "BrakePressureLow","description": "Brake pressure below threshold"}
      ]
    }

Usage::

    db = DiagDB.load("ecu_diag.json")
    server = db.build_server("vcan0")
    client = DiagClient(DiagLoopback(server))
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, List, Optional


class DiagDBEntry:
    """One DID or DTC definition from the database."""
    def __init__(self, id_int: int, name: str, **attrs):
        self.id = id_int
        self.name = name
        self.attrs = attrs


class DiagDB:
    """Minimal diagnostic database loaded from a JSON file."""

    def __init__(self, name: str, dids: List[dict], dtcs: List[dict]):
        self.name = name
        self.dids = dids   # raw dicts from JSON
        self.dtcs = dtcs   # raw dicts from JSON

    @classmethod
    def load(cls, path) -> "DiagDB":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, d: dict) -> "DiagDB":
        return cls(
            name=d.get("name", ""),
            dids=d.get("dids", []),
            dtcs=d.get("dtcs", []),
        )

    def to_dict(self) -> dict:
        return {"name": self.name, "dids": self.dids, "dtcs": self.dtcs}

    def did_map(self) -> Dict[int, bytes]:
        """Return {did_id: default_bytes} for populating a UdsServer."""
        result = {}
        for entry in self.dids:
            did_id = int(entry["id"], 16) if isinstance(entry["id"], str) else int(entry["id"])
            length = int(entry.get("length", 1))
            encoding = entry.get("encoding", "hex")
            default = entry.get("default", "")
            if default and encoding == "ascii":
                val = default.encode("ascii", errors="replace")[:length].ljust(length, b"\x00")
            elif default:
                try:
                    val = bytes.fromhex(default.replace(" ", ""))[:length].ljust(length, b"\x00")
                except ValueError:
                    val = bytes(length)
            else:
                val = bytes(length)
            result[did_id] = val
        return result

    def dtc_map(self) -> Dict[int, int]:
        """Return {dtc_code: status_byte} for pre-populating a UdsServer."""
        result = {}
        for entry in self.dtcs:
            code = int(entry["code"], 16) if isinstance(entry["code"], str) else int(entry["code"])
            status = int(entry.get("status", "0x00"), 16) if isinstance(entry.get("status", 0), str) else int(entry.get("status", 0))
            result[code] = status
        return result

    def build_server(self, channel: str = "vcan0", **kwargs):
        """Build a UdsServer pre-configured with this database's DIDs and DTCs."""
        from opensdv.protocols.uds import UdsServer
        server = UdsServer(channel, dids=self.did_map(), **kwargs)
        for code, status in self.dtc_map().items():
            server.dtcs[code] = status
        return server

    def did_names(self) -> Dict[int, str]:
        return {
            (int(e["id"], 16) if isinstance(e["id"], str) else int(e["id"])): e.get("name", "")
            for e in self.dids
        }

    def dtc_names(self) -> Dict[int, str]:
        return {
            (int(e["code"], 16) if isinstance(e["code"], str) else int(e["code"])): e.get("name", "")
            for e in self.dtcs
        }
