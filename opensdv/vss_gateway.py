"""openSDV VSS Gateway — COVESA Vehicle Signal Specification bridge.

[SW-OS-003: maps COVESA VSS paths (Vehicle.Speed, Vehicle.ADAS.CruiseControl.*) to UDS DIDs]

Aggregates signals from all 6 SDV domain services:
  ADAS       svc 0x0001  DoIP + SOME/IP :30500  (speed, CC state)
  Cockpit    svc 0x0003  SOME/IP :30503          (media, HVAC)
  Body/BCM   svc 0x0004  SOME/IP :30504          (lights, safety)
  Powertrain svc 0x0006  SOME/IP :30505          (BMS SoC, motor RPM)

Usage::

    from opensdv.vss_gateway import VssSignalCatalog, VssAggregator

    agg = VssAggregator()
    snap = agg.snapshot()
    print(snap["Vehicle.Speed"])                           # 85
    print(snap["Vehicle.Powertrain.TractionBattery.StateOfCharge.Current"])  # 72
"""
import json
import select
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


# ── VSS Catalog ────────────────────────────────────────────────────────────────
# Each entry maps a COVESA VSS 4.0 path to its transport source(s).
# someip_decode: callable(payload: bytes) -> value | None

_BUILTIN_CATALOG = [
    # ── ADAS / Chassis (svc 0x0001 via DoIP + SOME/IP :30500) ──
    {
        "path": "Vehicle.Speed",
        "description": "Measured vehicle speed (km/h).",
        "unit": "km/h", "datatype": "uint16",
        "uds_did": 0x0101, "did_decode": "uint16_be",
        "someip_service": 0x0001, "someip_method": 0x8001,
        "someip_port": 30500,
        "someip_decode": lambda p: struct.unpack(">H", p[0:2])[0] if len(p) >= 2 else None,
    },
    {
        "path": "Vehicle.ADAS.CruiseControl.IsActive",
        "description": "True when cruise control is actively maintaining speed.",
        "unit": "", "datatype": "bool",
        "uds_did": 0x0102, "did_decode": "bit0",
        "someip_service": 0x0001, "someip_method": 0x8001,
        "someip_port": 30500,
        "someip_decode": lambda p: bool(p[2] & 0x01) if len(p) >= 3 else None,
    },
    {
        "path": "Vehicle.ADAS.CruiseControl.IsEnabled",
        "description": "True when cruise control is enabled.",
        "unit": "", "datatype": "bool",
        "uds_did": 0x0102, "did_decode": "bit1",
        "someip_service": 0x0001, "someip_method": 0x8001,
        "someip_port": 30500,
        "someip_decode": lambda p: bool((p[2] >> 1) & 0x01) if len(p) >= 3 else None,
    },
    {
        "path": "Vehicle.ADAS.CruiseControl.SpeedSet",
        "description": "Target speed set for cruise control (km/h).",
        "unit": "km/h", "datatype": "uint16",
        "uds_did": 0x0102, "did_decode": "uint16_be_offset2",
        "someip_service": 0x0001, "someip_method": 0x8001,
        "someip_port": 30500,
        "someip_decode": lambda p: struct.unpack(">H", p[3:5])[0] if len(p) >= 5 else None,
    },
    # ── Digital Cockpit / IVI (svc 0x0003, SOME/IP :30503) ──
    {
        "path": "Vehicle.Cabin.Infotainment.Media.IsPlaying",
        "description": "True when media is playing.",
        "unit": "", "datatype": "bool",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0003, "someip_method": 0x8001,
        "someip_port": 30503,
        "someip_decode": lambda p: bool(p[1]) if len(p) >= 2 else None,
    },
    {
        "path": "Vehicle.Cabin.Infotainment.Media.Volume",
        "description": "Media volume level (0–100).",
        "unit": "%", "datatype": "uint8",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0003, "someip_method": 0x8001,
        "someip_port": 30503,
        "someip_decode": lambda p: p[2] if len(p) >= 3 else None,
    },
    {
        "path": "Vehicle.Cabin.HVAC.Station.Row1.Left.Temperature",
        "description": "HVAC temperature setpoint for driver zone (°C).",
        "unit": "°C", "datatype": "uint8",
        "uds_did": 0x0112, "did_decode": None,
        "someip_service": 0x0003, "someip_method": 0x8002,
        "someip_port": 30503,
        "someip_decode": lambda p: p[0] if len(p) >= 1 else None,
    },
    {
        "path": "Vehicle.Cabin.HVAC.IsAirConditioningActive",
        "description": "True when A/C compressor is active.",
        "unit": "", "datatype": "bool",
        "uds_did": 0x0112, "did_decode": None,
        "someip_service": 0x0003, "someip_method": 0x8002,
        "someip_port": 30503,
        "someip_decode": lambda p: bool(p[2]) if len(p) >= 3 else None,
    },
    {
        "path": "Vehicle.Cabin.HVAC.AmbientAirTemperature",
        "description": "Ambient outside temperature (°C).",
        "unit": "°C", "datatype": "int8",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0003, "someip_method": 0x8002,
        "someip_port": 30503,
        "someip_decode": lambda p: struct.unpack("b", bytes([p[3]]))[0] if len(p) >= 4 else None,
    },
    # ── Body / BCM (svc 0x0004, SOME/IP :30504) ──
    {
        "path": "Vehicle.Body.Lights.IsBackupOn",
        "description": "True when rear/backup light is on.",
        "unit": "", "datatype": "bool",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0004, "someip_method": 0x8001,
        "someip_port": 30504,
        "someip_decode": lambda p: bool(p[0] & 0x01) if len(p) >= 1 else None,
    },
    {
        "path": "Vehicle.Body.Horn.IsActive",
        "description": "True when horn is active.",
        "unit": "", "datatype": "bool",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0004, "someip_method": 0x8001,
        "someip_port": 30504,
        "someip_decode": lambda p: bool(p[0] & 0x02) if len(p) >= 1 else None,
    },
    {
        "path": "Vehicle.Body.Door.Row1.Left.IsOpen",
        "description": "True when driver door is open.",
        "unit": "", "datatype": "bool",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0004, "someip_method": 0x8001,
        "someip_port": 30504,
        "someip_decode": lambda p: bool(p[1] & 0x01) if len(p) >= 2 else None,
    },
    {
        "path": "Vehicle.OBD.DriverSeatbeltFastened",
        "description": "True when driver seatbelt is fastened.",
        "unit": "", "datatype": "bool",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0004, "someip_method": 0x8002,
        "someip_port": 30504,
        "someip_decode": lambda p: bool(p[0] & 0x01) if len(p) >= 1 else None,
    },
    # ── Powertrain / BMS (svc 0x0006, SOME/IP :30505) ──
    {
        "path": "Vehicle.Powertrain.TractionBattery.StateOfCharge.Current",
        "description": "High-voltage battery state of charge (%).",
        "unit": "%", "datatype": "uint8",
        "uds_did": 0x0113, "did_decode": None,
        "someip_service": 0x0006, "someip_method": 0x8001,
        "someip_port": 30505,
        "someip_decode": lambda p: p[0] if len(p) >= 1 else None,
    },
    {
        "path": "Vehicle.Powertrain.TractionBattery.Temperature.Average",
        "description": "Average battery pack temperature (°C).",
        "unit": "°C", "datatype": "int8",
        "uds_did": 0x0113, "did_decode": None,
        "someip_service": 0x0006, "someip_method": 0x8001,
        "someip_port": 30505,
        "someip_decode": lambda p: struct.unpack("b", bytes([p[3]]))[0] if len(p) >= 4 else None,
    },
    {
        "path": "Vehicle.Powertrain.TractionBattery.CellVoltage.Max",
        "description": "Max cell voltage in the pack (mV).",
        "unit": "mV", "datatype": "uint16",
        "uds_did": 0x0113, "did_decode": None,
        "someip_service": 0x0006, "someip_method": 0x8001,
        "someip_port": 30505,
        "someip_decode": lambda p: struct.unpack(">H", p[1:3])[0] if len(p) >= 3 else None,
    },
    {
        "path": "Vehicle.Powertrain.ElectricMotor.Speed",
        "description": "Electric motor speed (RPM).",
        "unit": "rpm", "datatype": "uint16",
        "uds_did": 0x0113, "did_decode": None,
        "someip_service": 0x0006, "someip_method": 0x8002,
        "someip_port": 30505,
        "someip_decode": lambda p: struct.unpack(">H", p[0:2])[0] if len(p) >= 2 else None,
    },
    {
        "path": "Vehicle.Powertrain.ElectricMotor.Torque",
        "description": "Electric motor torque (Nm, negative=regen).",
        "unit": "Nm", "datatype": "int16",
        "uds_did": None, "did_decode": None,
        "someip_service": 0x0006, "someip_method": 0x8002,
        "someip_port": 30505,
        "someip_decode": lambda p: struct.unpack(">h", p[2:4])[0] if len(p) >= 4 else None,
    },
    # ── Legacy (keep backward compat) ──
    {
        "path": "Vehicle.TravelledDistance",
        "description": "Odometer reading (not mapped in this ECU stub).",
        "unit": "km", "datatype": "float",
        "uds_did": None, "did_decode": None,
        "someip_service": None, "someip_method": None,
        "someip_port": None,
        "someip_decode": None,
    },
]


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class VssSignal:
    path: str
    description: str
    unit: str
    datatype: str
    uds_did: Optional[int]
    did_decode: Optional[str]
    someip_service: Optional[int]
    someip_method: Optional[int]
    someip_port: Optional[int] = None
    someip_decode: Optional[Callable] = field(default=None, repr=False)


# ── Catalog ───────────────────────────────────────────────────────────────────

class VssSignalCatalog:
    """In-memory VSS signal catalog — 18 paths across 4 SDV domains."""

    def __init__(self):
        self._signals: list[VssSignal] = []

    def load(self, path: Optional[str] = None) -> "VssSignalCatalog":
        if path is None:
            entries = _BUILTIN_CATALOG
        else:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
            entries = []
            for vss_path, meta in raw.items():
                did_hex = meta.get("uds_did") or meta.get("uds_did_ref")
                entries.append({
                    "path": vss_path,
                    "description": meta.get("description", ""),
                    "unit": meta.get("unit", ""),
                    "datatype": meta.get("datatype", "string"),
                    "uds_did": int(did_hex, 16) if did_hex else None,
                    "did_decode": "uint16_be",
                    "someip_service": None,
                    "someip_method": None,
                    "someip_port": None,
                    "someip_decode": None,
                })

        self._signals = [
            VssSignal(
                path=e["path"],
                description=e["description"],
                unit=e["unit"],
                datatype=e["datatype"],
                uds_did=e.get("uds_did"),
                did_decode=e.get("did_decode"),
                someip_service=e.get("someip_service"),
                someip_method=e.get("someip_method"),
                someip_port=e.get("someip_port"),
                someip_decode=e.get("someip_decode"),
            )
            for e in entries
        ]
        return self

    def signals(self) -> list[VssSignal]:
        return list(self._signals)

    def lookup(self, vss_path: str) -> Optional[VssSignal]:
        for s in self._signals:
            if s.path == vss_path:
                return s
        return None


# ── DoIP framing ──────────────────────────────────────────────────────────────

_DOIP_VER    = 0x02
_DOIP_INV    = 0xFD
_TESTER_ADDR = 0x0E80
_ECU_ADDR    = 0x0001
_PT_ROUT_REQ  = 0x0005
_PT_ROUT_RESP = 0x0006
_PT_DIAG      = 0x8001
_PT_DIAG_ACK  = 0x8002


class _DoipConn:
    def __init__(self, host: str, port: int, timeout: float = 3.0):
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        payload = struct.pack(">HB", _TESTER_ADDR, 0x00) + b"\x00" * 4
        self._send(_PT_ROUT_REQ, payload)
        ptype, body = self._recv()
        if ptype != _PT_ROUT_RESP or (len(body) > 4 and body[4] != 0x10):
            raise ConnectionError("DoIP routing activation failed")

    def _send(self, ptype: int, payload: bytes = b"") -> None:
        self._sock.sendall(struct.pack(">BBHI", _DOIP_VER, _DOIP_INV, ptype, len(payload)) + payload)

    def _recv(self):
        hdr = self._recv_exact(8)
        ptype = struct.unpack(">H", hdr[2:4])[0]
        length = struct.unpack(">I", hdr[4:8])[0]
        return ptype, (self._recv_exact(length) if length else b"")

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("DoIP connection closed")
            buf += chunk
        return buf

    def uds(self, req: bytes) -> bytes:
        hdr = struct.pack(">HH", _TESTER_ADDR, _ECU_ADDR)
        self._send(_PT_DIAG, hdr + req)
        while True:
            ptype, body = self._recv()
            if ptype != _PT_DIAG_ACK:
                return body[4:]

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass

    def __enter__(self): return self
    def __exit__(self, *_): self.close()


# ── DID response decoder ──────────────────────────────────────────────────────

def _decode_did_payload(payload: bytes, decode_spec: str, datatype: str) -> Any:
    if not payload:
        return None
    try:
        if decode_spec == "uint16_be":
            return struct.unpack(">H", payload[:2])[0]
        if decode_spec == "uint16_be_offset2":
            if len(payload) < 4:
                return None
            return struct.unpack(">H", payload[2:4])[0]
        if decode_spec == "bit0":
            return bool(payload[0] & 0x01)
        if decode_spec == "bit1":
            return bool(payload[0] & 0x02)
    except struct.error:
        pass
    return None


# ── SOME/IP listener ──────────────────────────────────────────────────────────

_SOMEIP_HDR = 16  # bytes

def _someip_receive(port: int, svc_id: int, method_id: int,
                    timeout: float = 1.5) -> Optional[bytes]:
    """Open UDP socket on *port*, wait for a SOME/IP notification matching
    svc_id + method_id, return the payload bytes.  Returns None on timeout."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", port))
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            ready, _, _ = select.select([sock], [], [], remaining)
            if not ready:
                return None
            data, _ = sock.recvfrom(512)
            if len(data) < _SOMEIP_HDR:
                continue
            s = struct.unpack(">HH", data[0:4])
            if s[0] != svc_id or s[1] != method_id:
                continue
            length = struct.unpack(">I", data[4:8])[0]
            if length < 8:
                return b""
            return data[_SOMEIP_HDR : _SOMEIP_HDR + (length - 8)]
    except OSError:
        return None
    finally:
        try:
            sock.close()
        except OSError:
            pass


# ── Cache for SOME/IP snapshots (per port+method, 2s TTL) ────────────────────

_snap_cache: dict[tuple, tuple[float, Optional[bytes]]] = {}

def _someip_receive_cached(port: int, svc_id: int, method_id: int,
                            timeout: float = 1.5) -> Optional[bytes]:
    key = (port, svc_id, method_id)
    cached = _snap_cache.get(key)
    if cached and (time.monotonic() - cached[0]) < 2.0:
        return cached[1]
    result = _someip_receive(port, svc_id, method_id, timeout)
    _snap_cache[key] = (time.monotonic(), result)
    return result


# ── Legacy gateway (DoIP only — preserved for backward compat) ────────────────

class VssGateway:
    """Read VSS signals from the ADAS ECU via DoIP/UDS only (legacy).
    Use VssAggregator for multi-domain reads."""

    def __init__(self, host: str = "localhost", doip_port: int = 13400,
                 someip_port: int = 30500,
                 catalog: Optional[VssSignalCatalog] = None):
        self._host       = host
        self._doip_port  = doip_port
        self._someip_port = someip_port
        if catalog is None:
            catalog = VssSignalCatalog()
            catalog.load()
        self._catalog = catalog

    def _read_did_raw(self, conn: _DoipConn, did: int, _cache: dict) -> Optional[bytes]:
        if did in _cache:
            return _cache[did]
        resp = conn.uds(bytes([0x22, (did >> 8) & 0xFF, did & 0xFF]))
        if resp and resp[0] == 0x62:
            payload = resp[3:]
            _cache[did] = payload
            return payload
        _cache[did] = None
        return None

    def read(self, vss_path: str) -> dict:
        sig = self._catalog.lookup(vss_path)
        ts = int(time.time() * 1000)
        if sig is None:
            return {"path": vss_path, "value": None, "unit": "", "source": None,
                    "timestamp_ms": ts, "error": "not in catalog"}
        if sig.uds_did is None:
            return {"path": vss_path, "value": None, "unit": sig.unit, "source": None,
                    "timestamp_ms": ts, "error": "no transport mapping"}
        try:
            with _DoipConn(self._host, self._doip_port) as conn:
                payload = self._read_did_raw(conn, sig.uds_did, {})
                value = _decode_did_payload(payload, sig.did_decode, sig.datatype) if payload else None
            return {"path": vss_path, "value": value, "unit": sig.unit, "source": "uds",
                    "timestamp_ms": ts}
        except (ConnectionRefusedError, OSError) as e:
            return {"path": vss_path, "value": None, "unit": sig.unit, "source": "uds",
                    "timestamp_ms": ts, "error": f"ECU unreachable: {e}"}

    def read_all(self) -> list[dict]:
        ts = int(time.time() * 1000)
        results = []
        try:
            with _DoipConn(self._host, self._doip_port) as conn:
                cache: dict = {}
                for sig in self._catalog.signals():
                    if sig.uds_did is None:
                        results.append({"path": sig.path, "value": None, "unit": sig.unit,
                                        "source": None, "timestamp_ms": ts})
                        continue
                    payload = self._read_did_raw(conn, sig.uds_did, cache)
                    value = _decode_did_payload(payload, sig.did_decode, sig.datatype) if payload else None
                    results.append({"path": sig.path, "value": value, "unit": sig.unit,
                                    "source": "uds", "timestamp_ms": ts})
        except (ConnectionRefusedError, OSError):
            for sig in self._catalog.signals():
                results.append({"path": sig.path, "value": None, "unit": sig.unit,
                                 "source": None, "timestamp_ms": ts, "error": "ECU unreachable"})
        return results

    def snapshot(self) -> dict:
        return {r["path"]: r["value"] for r in self.read_all()}


# ── Multi-domain aggregator (SDV) ─────────────────────────────────────────────

class VssAggregator:
    """Aggregate VSS signals from all 6 SDV domains.

    Reads from DoIP/UDS (ADAS) and SOME/IP (IVI, Body, Powertrain).
    Hardware-agnostic: callers address Vehicle.* paths, not ECU addresses.

    Port map (QEMU forwarded on localhost, or Hypervisor internal IPs):
        ADAS DoIP   :13400    ADAS SOME/IP :30500
        Cockpit IVI :30503    Body/BCM     :30504
        Powertrain  :30505
    """

    def __init__(
        self,
        host: str = "localhost",
        doip_port: int = 13400,
        catalog: Optional[VssSignalCatalog] = None,
        someip_timeout: float = 1.5,
    ):
        self._host           = host
        self._doip_port      = doip_port
        self._someip_timeout = someip_timeout
        if catalog is None:
            catalog = VssSignalCatalog()
            catalog.load()
        self._catalog = catalog

    # ── SOME/IP read ──────────────────────────────────────────────────────────

    def _read_someip(self, sig: VssSignal) -> Any:
        if sig.someip_service is None or sig.someip_port is None or sig.someip_decode is None:
            return None
        payload = _someip_receive_cached(
            sig.someip_port, sig.someip_service, sig.someip_method, self._someip_timeout
        )
        if payload is None:
            return None
        try:
            return sig.someip_decode(payload)
        except (IndexError, struct.error):
            return None

    # ── DoIP read ─────────────────────────────────────────────────────────────

    def _read_doip(self, sigs: list[VssSignal]) -> dict[str, Any]:
        """Read all DoIP-mapped signals in one connection, return {path: value}."""
        result: dict[str, Any] = {}
        try:
            with _DoipConn(self._host, self._doip_port) as conn:
                cache: dict = {}
                for sig in sigs:
                    if sig.uds_did is None:
                        continue
                    if sig.uds_did in cache:
                        raw = cache[sig.uds_did]
                    else:
                        resp = conn.uds(bytes([0x22, (sig.uds_did >> 8) & 0xFF, sig.uds_did & 0xFF]))
                        raw = resp[3:] if (resp and resp[0] == 0x62) else None
                        cache[sig.uds_did] = raw
                    if raw and sig.did_decode:
                        result[sig.path] = _decode_did_payload(raw, sig.did_decode, sig.datatype)
        except (ConnectionRefusedError, OSError):
            pass
        return result

    # ── Public API ────────────────────────────────────────────────────────────

    def read(self, vss_path: str) -> dict:
        """Read one VSS signal — tries SOME/IP first (live), falls back to DoIP."""
        sig = self._catalog.lookup(vss_path)
        ts  = int(time.time() * 1000)
        if sig is None:
            return {"path": vss_path, "value": None, "unit": "", "source": None,
                    "timestamp_ms": ts, "error": "not in catalog"}

        # Try SOME/IP first (sub-second live event)
        value = self._read_someip(sig)
        if value is not None:
            return {"path": vss_path, "value": value, "unit": sig.unit,
                    "source": f"someip:0x{sig.someip_service:04X}:0x{sig.someip_method:04X}",
                    "timestamp_ms": ts}

        # Fall back to DoIP/UDS
        if sig.uds_did is not None:
            doip_vals = self._read_doip([sig])
            if vss_path in doip_vals:
                return {"path": vss_path, "value": doip_vals[vss_path], "unit": sig.unit,
                        "source": "uds", "timestamp_ms": ts}

        return {"path": vss_path, "value": None, "unit": sig.unit,
                "source": None, "timestamp_ms": ts, "error": "no live data"}

    def read_all(self) -> list[dict]:
        """Read all catalog signals — groups by transport, one pass each."""
        ts   = int(time.time() * 1000)
        sigs = self._catalog.signals()

        # Collect DoIP reads in one connection
        doip_sigs  = [s for s in sigs if s.uds_did is not None]
        doip_vals  = self._read_doip(doip_sigs)

        # SOME/IP reads per unique (port, svc, method)
        someip_vals: dict[str, Any] = {}
        for sig in sigs:
            if sig.someip_service is None:
                continue
            val = self._read_someip(sig)
            if val is not None:
                someip_vals[sig.path] = val

        results = []
        for sig in sigs:
            # SOME/IP takes priority (live event > UDS poll)
            if sig.path in someip_vals:
                results.append({
                    "path": sig.path, "value": someip_vals[sig.path], "unit": sig.unit,
                    "source": f"someip:0x{sig.someip_service:04X}", "timestamp_ms": ts,
                })
            elif sig.path in doip_vals:
                results.append({
                    "path": sig.path, "value": doip_vals[sig.path], "unit": sig.unit,
                    "source": "uds", "timestamp_ms": ts,
                })
            else:
                results.append({
                    "path": sig.path, "value": None, "unit": sig.unit,
                    "source": None, "timestamp_ms": ts,
                })
        return results

    def snapshot(self) -> dict:
        """Return hardware-agnostic {Vehicle.*: value} dict."""
        return {r["path"]: r["value"] for r in self.read_all()}
