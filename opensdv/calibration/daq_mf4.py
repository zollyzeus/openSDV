"""DaqMf4Recorder: record XCP DAQ measurements to MF4 format via asammdf.

Usage::

    from opensdv.calibration.daq_mf4 import DaqMf4Recorder

    recorder = DaqMf4Recorder(xcp_master, a2l_vars)
    recorder.add_measurement("EngineRPM", event=0)
    recorder.add_measurement("VehicleSpeed", event=0)
    with recorder:
        time.sleep(1.0)   # collect samples
    recorder.save("/tmp/session.mf4")

The recorder starts a background thread that polls the XCP master's DAQ queue and
accumulates (timestamp, value) pairs per measurement. When saved, each measurement
becomes an asammdf Channel in an MF4 file.

Without a live XCP master (xcp_master=None), the recorder still accumulates
injected samples via inject() and can save them to MF4. This is the offline /
test-only path.
"""
from __future__ import annotations
import time
import threading
from typing import Dict, List, Optional, Tuple


class DaqMf4Recorder:
    """Record XCP DAQ measurements to MF4.

    Parameters
    ----------
    xcp_master : XcpMaster or None
        Live XCP connection. When None, samples must be injected via inject().
    a2l_vars : dict
        A2L variables dict from parse_full() or parse() — {name: {address, type, ...}}.
    """

    def __init__(self, xcp_master=None, a2l_vars=None):
        self._xcp = xcp_master
        self._vars = a2l_vars or {}
        self._channels: List[dict] = []        # {name, address, type, event}
        self._samples: Dict[str, List[Tuple[float, float]]] = {}  # name → [(ts, val)]
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._t0 = 0.0

    def add_measurement(self, name: str, event: int = 0):
        """Register a measurement to record."""
        v = self._vars.get(name)
        if v is None and self._xcp is not None:
            raise KeyError(f"A2L measurement {name!r} not found")
        self._channels.append({
            "name": name,
            "address": v["address"] if v else 0,
            "type": v["type"] if v else "f32",
            "event": event,
        })
        self._samples[name] = []

    def inject(self, name: str, value: float, timestamp: Optional[float] = None):
        """Inject a sample directly (offline / test path)."""
        if name not in self._samples:
            self._samples[name] = []
        ts = timestamp if timestamp is not None else time.monotonic() - self._t0
        self._samples[name].append((ts, value))

    def start(self):
        """Start DAQ recording. Called by context manager __enter__."""
        self._t0 = time.monotonic()
        self._running = True
        if self._xcp is not None:
            self._thread = threading.Thread(target=self._poll_loop, daemon=True)
            self._thread.start()

    def stop(self):
        """Stop DAQ recording. Called by context manager __exit__."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.stop()

    def _poll_loop(self):
        """Background thread: poll XCP SHORT_UPLOAD for each registered measurement."""
        from opensdv.core.a2l import _decode_type  # noqa: F401 — used below
        import struct

        _fmt = {"u8": "B", "i8": "b", "u16": "<H", "i16": "<h",
                "u32": "<I", "i32": "<i", "f32": "<f"}
        _size = {"u8": 1, "i8": 1, "u16": 2, "i16": 2, "u32": 4, "i32": 4, "f32": 4}

        while self._running:
            ts = time.monotonic() - self._t0
            for ch in self._channels:
                try:
                    dtype = ch["type"]
                    n = _size.get(dtype, 1)
                    raw = self._xcp.short_upload(ch["address"], n)
                    val = struct.unpack(_fmt.get(dtype, "B"), raw[:n])[0]
                    self._samples[ch["name"]].append((ts, float(val)))
                except Exception:
                    pass
            time.sleep(0.01)  # 10 ms polling interval

    def sample_count(self, name: str) -> int:
        return len(self._samples.get(name, []))

    def get_samples(self, name: str) -> List[Tuple[float, float]]:
        """Return list of (timestamp_seconds, value) for the named measurement."""
        return list(self._samples.get(name, []))

    def save(self, path: str, channel_group_name: str = "DAQ"):
        """Save all recorded measurements to an MF4 file.

        Requires asammdf. Raises ImportError if not available.
        """
        try:
            from asammdf import MDF, Signal
            import numpy as np
        except ImportError:
            raise ImportError("asammdf is required for MF4 output: pip install asammdf") from None

        mdf = MDF()
        signals = []
        for ch in self._channels:
            name = ch["name"]
            pairs = self._samples.get(name, [])
            if not pairs:
                continue
            timestamps = np.array([p[0] for p in pairs], dtype=np.float64)
            values = np.array([p[1] for p in pairs], dtype=np.float64)
            sig = Signal(samples=values, timestamps=timestamps, name=name,
                         unit=self._vars.get(name, {}).get("unit", ""))
            signals.append(sig)
        if signals:
            mdf.append(signals, acq_name=channel_group_name)
        mdf.save(path, overwrite=True)
        return {"channels": len(signals), "path": path}
