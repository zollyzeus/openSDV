"""Live signal strip chart: a time-windowed rolling buffer for each named signal.

Usage in a test script or CAPL handler::

    chart = StripChart(window_s=10.0)
    chart.push("VehicleSpeed", t, 80.0)
    chart.push("CC_SetSpeed",  t, 80.0)
    view = chart.view("VehicleSpeed")
    # view = {"values": [...], "times": [...], "min": ..., "max": ..., "current": ...}

The ``window_s`` parameter controls how far back in time the buffer reaches.
Older samples are evicted automatically on the next ``push`` or ``view`` call.
Thread-safe: ``push`` and ``view`` are protected by a per-signal lock.

SSE feed (requires Flask / streaming response)::

    for chunk in chart.sse_stream("VehicleSpeed", poll_ms=200):
        # chunk is a b"data: {...}\\n\\n" bytes object
        pass

The strip chart is published on the web API as ``GET /api/v1/live`` (SSE) and
``GET /api/v1/live/{signal}`` (JSON snapshot).
"""
import json
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class _SignalBuf:
    name: str
    window_s: float
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    times: deque = field(default_factory=deque, repr=False)
    values: deque = field(default_factory=deque, repr=False)


class StripChart:
    """Multi-signal rolling window buffer.

    Parameters
    ----------
    window_s : float
        How many seconds of history to keep (default 10 s).
    max_per_signal : int
        Hard cap on samples per signal regardless of time (default 10 000).
    """

    def __init__(self, window_s: float = 10.0, max_per_signal: int = 10_000):
        self._window_s = window_s
        self._max = max_per_signal
        self._signals: Dict[str, _SignalBuf] = {}
        self._global_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Write path
    # ------------------------------------------------------------------

    def push(self, signal: str, t: float, value: float):
        """Record a sample.  ``t`` is a monotonic or wall-clock float (seconds)."""
        buf = self._get_or_create(signal)
        cutoff = t - self._window_s
        with buf.lock:
            buf.times.append(t)
            buf.values.append(value)
            # evict old samples
            while buf.times and buf.times[0] < cutoff:
                buf.times.popleft()
                buf.values.popleft()
            # hard cap
            while len(buf.values) > self._max:
                buf.times.popleft()
                buf.values.popleft()

    def push_dict(self, t: float, signals: Dict[str, float]):
        """Push multiple signals at the same timestamp."""
        for name, value in signals.items():
            self.push(name, t, value)

    # ------------------------------------------------------------------
    # Read path
    # ------------------------------------------------------------------

    def view(self, signal: str, since: Optional[float] = None) -> dict:
        """Return a snapshot dict for one signal.

        Returns ``{"values": [...], "times": [...], "min": ..., "max": ..., "current": ...}``.
        ``since`` prunes samples older than that timestamp before returning.
        """
        buf = self._signals.get(signal)
        if buf is None:
            return {"values": [], "times": [], "min": None, "max": None, "current": None,
                    "signal": signal}
        with buf.lock:
            times = list(buf.times)
            values = list(buf.values)
        if since is not None:
            pairs = [(t, v) for t, v in zip(times, values) if t >= since]
            if pairs:
                times, values = zip(*pairs)
                times, values = list(times), list(values)
            else:
                times, values = [], []
        if not values:
            return {"values": [], "times": [], "min": None, "max": None, "current": None,
                    "signal": signal}
        return {
            "signal": signal,
            "values": values,
            "times": times,
            "min": min(values),
            "max": max(values),
            "current": values[-1],
            "count": len(values),
        }

    def signals(self) -> List[str]:
        """Return names of all tracked signals."""
        with self._global_lock:
            return list(self._signals)

    def snapshot(self) -> dict:
        """Return a compact ``{signal: current_value}`` dict."""
        result = {}
        with self._global_lock:
            names = list(self._signals)
        for name in names:
            v = self.view(name)
            result[name] = v["current"]
        return result

    # ------------------------------------------------------------------
    # SSE generator
    # ------------------------------------------------------------------

    def sse_stream(self, signal: Optional[str] = None, poll_ms: float = 200.0):
        """Generator that yields SSE-formatted bytes.

        If ``signal`` is None, all currently tracked signals are included in
        each chunk.  Caller is responsible for the streaming HTTP response.
        """
        while True:
            if signal:
                data = json.dumps(self.view(signal))
            else:
                data = json.dumps({"t": time.time(), "signals": self.snapshot()})
            yield b"data: " + data.encode() + b"\n\n"
            time.sleep(poll_ms / 1000.0)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _get_or_create(self, name: str) -> _SignalBuf:
        with self._global_lock:
            if name not in self._signals:
                self._signals[name] = _SignalBuf(name=name, window_s=self._window_s)
            return self._signals[name]


# Global chart instance used by the web API and CAPL runtime.
_chart = StripChart(window_s=30.0)
