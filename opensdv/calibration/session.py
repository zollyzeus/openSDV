"""CalSession: XCP-based calibration session.

Wraps an XcpMaster + A2L database to provide a CANape-style interface:
  - read_measurement(name) → physical value (using COMPU_METHOD)
  - write_characteristic(name, value) → converts physical→internal, writes via XCP
  - switch_page(segment, page) → XCP SET_CAL_PAGE
  - snapshot() / restore_snapshot() → save/restore characteristic values in-process
  - to_cdfx() / from_cdfx(cdfx_file) → export/import via CDFX

The session works without a live XCP connection: pass xcp_master=None for a
"database-only" session that tracks values in-memory (useful for unit tests and
offline calibration editing).
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple
from opensdv.core.a2l import to_physical, to_internal, parse_full
from opensdv.calibration.cdfx import CdfxFile


class CalSession:
    """Calibration session backed by an A2L database and optionally an XCP master.

    Parameters
    ----------
    a2l_text : str
        Raw A2L file content (string). Parsed on construction.
    xcp_master : XcpMaster or None
        Live XCP connection. When None, all reads/writes are in-memory only.
    """

    def __init__(self, a2l_text: str, xcp_master=None):
        self._vars, self._cms, self._tabs, self._axes, self._vtabs = parse_full(a2l_text)
        self._xcp = xcp_master
        # In-memory value store (used when xcp_master is None, or as write-back cache)
        self._values: Dict[str, Any] = {}
        # Map/curve axis override store
        self._map_axes: Dict[str, List[List[float]]] = {}
        self._map_values: Dict[str, List[float]] = {}
        self._snapshot: Dict[str, Any] = {}

    # ---- A2L access ----------------------------------------------------------

    def variables(self) -> Dict[str, dict]:
        return dict(self._vars)

    def measurements(self) -> Dict[str, dict]:
        return {n: v for n, v in self._vars.items() if v["kind"] == "MEASUREMENT"}

    def characteristics(self) -> Dict[str, dict]:
        return {n: v for n, v in self._vars.items() if v["kind"] == "CHARACTERISTIC"}

    def _cm_for(self, name: str):
        cm_name = self._vars[name].get("compu_method", "")
        return self._cms.get(cm_name)

    # ---- read / write --------------------------------------------------------

    def read_measurement(self, name: str) -> float:
        """Read a MEASUREMENT. If xcp_master is set, reads via XCP SHORT_UPLOAD."""
        v = self._vars.get(name)
        if v is None:
            raise KeyError(name)
        if self._xcp is not None:
            raw = self._xcp.short_upload(v["address"], _sizeof(v["type"]))
            internal = _decode(raw, v["type"])
        else:
            internal = float(self._values.get(name, 0.0))
        cm = self._cm_for(name)
        return to_physical(internal, cm, self._tabs, self._vtabs) if cm else internal

    def write_characteristic(self, name: str, physical_value: float):
        """Write a scalar CHARACTERISTIC value. Converts physical→internal then writes via XCP."""
        v = self._vars.get(name)
        if v is None:
            raise KeyError(name)
        cm = self._cm_for(name)
        internal = to_internal(physical_value, cm) if cm else physical_value
        self._values[name] = internal
        if self._xcp is not None:
            data = _encode(internal, v["type"])
            self._xcp.short_download(v["address"], data)

    def inject_value(self, name: str, internal_value: float):
        """Set in-memory internal value for a MEASUREMENT (for offline / test use)."""
        self._values[name] = internal_value

    # ---- map / curve support -------------------------------------------------

    def set_curve(self, name: str, axis: List[float], values: List[float]):
        """Set a CURVE characteristic's axis points and function values."""
        self._map_axes[name] = [list(axis)]
        self._map_values[name] = list(values)

    def set_map(self, name: str, x_axis: List[float], y_axis: List[float],
                values: List[float]):
        """Set a MAP characteristic's axes and row-major values."""
        self._map_axes[name] = [list(x_axis), list(y_axis)]
        self._map_values[name] = list(values)

    def get_curve(self, name: str) -> Tuple[List[float], List[float]]:
        """Return (axis, values) for a CURVE characteristic."""
        axes = self._map_axes.get(name, [[]])
        vals = self._map_values.get(name, [])
        return axes[0], vals

    def get_map(self, name: str) -> Tuple[List[float], List[float], List[float]]:
        """Return (x_axis, y_axis, values) for a MAP characteristic."""
        axes = self._map_axes.get(name, [[], []])
        vals = self._map_values.get(name, [])
        return (axes[0] if len(axes) > 0 else [],
                axes[1] if len(axes) > 1 else [],
                vals)

    # ---- page switching (XCP SET_CAL_PAGE) -----------------------------------

    def switch_page(self, segment: int = 0, page: int = 0, mode: int = 0x83):
        """Switch calibration page via XCP SET_CAL_PAGE. No-op if xcp_master is None."""
        if self._xcp is not None:
            self._xcp.set_cal_page(segment, page, mode)

    # ---- snapshot ------------------------------------------------------------

    def snapshot(self):
        """Save current in-memory values as a snapshot."""
        self._snapshot = dict(self._values)

    def restore_snapshot(self):
        """Restore in-memory values from the last snapshot."""
        self._values = dict(self._snapshot)

    # ---- CDFX exchange -------------------------------------------------------

    def to_cdfx(self) -> CdfxFile:
        """Export current session values to a CdfxFile."""
        f = CdfxFile()
        chars = self.characteristics()
        for name, meta in chars.items():
            unit = meta.get("unit", "")
            desc = meta.get("description", "")
            subtype = meta.get("char_subtype", "VALUE")
            if subtype == "CURVE" and name in self._map_values:
                axes = self._map_axes.get(name, [[]])
                f.set_curve(name, axes[0] if axes else [], self._map_values[name], unit, desc)
            elif subtype == "MAP" and name in self._map_values:
                axes = self._map_axes.get(name, [[], []])
                f.set_map(name,
                          axes[0] if len(axes) > 0 else [],
                          axes[1] if len(axes) > 1 else [],
                          self._map_values[name], unit, desc)
            else:
                internal = self._values.get(name, 0.0)
                cm = self._cm_for(name)
                physical = to_physical(float(internal), cm, self._tabs, self._vtabs) if cm else float(internal)
                f.set_scalar(name, physical, unit, desc)
        return f

    def from_cdfx(self, cdfx_file: CdfxFile):
        """Import values from a CdfxFile into the session."""
        chars = self.characteristics()
        for name in cdfx_file.names():
            if name not in chars:
                continue
            c = cdfx_file.get(name)
            if c.type == "VALUE" and c.value is not None:
                self.write_characteristic(name, c.value)
            elif c.type == "CURVE":
                self.set_curve(name, c.axis[0] if c.axis else [], c.values)
            elif c.type == "MAP":
                x_ax = c.axis[0] if len(c.axis) > 0 else []
                y_ax = c.axis[1] if len(c.axis) > 1 else []
                self.set_map(name, x_ax, y_ax, c.values)


# ---- internal helpers --------------------------------------------------------

def _sizeof(dtype: str) -> int:
    return {"u8": 1, "i8": 1, "u16": 2, "i16": 2, "u32": 4, "i32": 4, "f32": 4}.get(dtype, 1)


def _decode(raw: bytes, dtype: str) -> float:
    import struct
    fmt = {"u8": "B", "i8": "b", "u16": "<H", "i16": "<h",
           "u32": "<I", "i32": "<i", "f32": "<f"}.get(dtype, "B")
    return struct.unpack(fmt, raw[:_sizeof(dtype)])[0]


def _encode(value: float, dtype: str) -> bytes:
    import struct
    fmt = {"u8": "B", "i8": "b", "u16": "<H", "i16": "<h",
           "u32": "<I", "i32": "<i", "f32": "<f"}.get(dtype, "B")
    return struct.pack(fmt, int(value) if dtype != "f32" else value)
