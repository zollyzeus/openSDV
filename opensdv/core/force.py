"""Signal forcing: periodically re-transmit a crafted CAN frame to hold a signal at a fixed value.

The active transmitter encodes the forced value into the message's payload (keeping all other
signals at their last known values) and injects via Trace.add() every period_ms milliseconds.
Passive-only forcing (no DBC/trace) just substitutes the value in SignalStore snapshots.
"""
import threading
import time


class ActiveForce:
    """Background transmitter that keeps a signal at a forced value by re-injecting frames."""

    def __init__(self, signal_name, forced_value, msg, last_values_fn, trace, period_ms=50):
        self.signal_name = signal_name
        self.forced_value = forced_value
        self._msg = msg
        self._last_values_fn = last_values_fn  # callable -> {name: val} for the message
        self._trace = trace
        self._period_s = max(period_ms, 10) / 1000.0
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"force-{signal_name}"
        )

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        from opensdv.core.dbc import encode
        while not self._stop.is_set():
            try:
                values = dict(self._last_values_fn())
                values[self.signal_name] = self.forced_value
                data = encode(self._msg, values)
                self._trace.add(self._msg.id, data)
            except Exception:
                pass
            self._stop.wait(self._period_s)

    def update(self, forced_value):
        self.forced_value = forced_value


class ForceRegistry:
    """Manages active forces; each force has an optional transmitter thread."""

    def __init__(self):
        self._forces = {}   # signal_name -> {"value", "period_ms", "active": ActiveForce|None}
        self._lock = threading.Lock()

    def set(self, signal_name, value, msg=None, last_values_fn=None, trace=None, period_ms=50):
        with self._lock:
            existing = self._forces.get(signal_name)
            if existing and existing.get("active"):
                existing["active"].stop()
            active = None
            if msg is not None and trace is not None and last_values_fn is not None:
                active = ActiveForce(signal_name, value, msg, last_values_fn, trace, period_ms)
                active.start()
            self._forces[signal_name] = {"value": value, "period_ms": period_ms, "active": active}

    def release(self, signal_name):
        with self._lock:
            entry = self._forces.pop(signal_name, None)
            if entry and entry.get("active"):
                entry["active"].stop()
            return entry is not None

    def get_overrides(self):
        """Returns {name: value} for all currently forced signals."""
        with self._lock:
            return {k: v["value"] for k, v in self._forces.items()}

    def list_all(self):
        with self._lock:
            return [{"signal": k, "value": v["value"], "period_ms": v["period_ms"],
                     "active": v["active"] is not None}
                    for k, v in self._forces.items()]

    def clear(self):
        with self._lock:
            for entry in self._forces.values():
                if entry.get("active"):
                    entry["active"].stop()
            self._forces.clear()
