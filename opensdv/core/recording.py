"""Signal recorder: captures decoded signal values during a recording window.

Usage:
    recording.start()          # record all signals
    recording.start(["RPM"])   # record selected signals only
    recording.stop()
    csv_text = recording.to_csv()
"""
import csv
import io
import json
import threading
import time


class SignalRecorder:
    def __init__(self):
        self._lock = threading.Lock()
        self._rows = []          # list of (timestamp, name, value, unit)
        self._filters = None     # None = all; set[str] = selected names
        self._state = "idle"     # "idle" | "recording"
        self._started = None
        self._checkpoints = []   # list of {"label": str, "t": float}
        self._label = None       # optional human-readable session label

    @property
    def state(self):
        return self._state

    def set_label(self, label):
        """Set a human-readable name for the current session. Returns the label."""
        label = (label or "").strip() or None
        with self._lock:
            self._label = label
        return label

    def get_label(self):
        with self._lock:
            return self._label

    def start(self, signal_names=None):
        with self._lock:
            self._rows = []
            self._filters = set(signal_names) if signal_names else None
            self._state = "recording"
            self._started = time.time()
            self._checkpoints = []
            self._label = None

    def stop(self):
        with self._lock:
            self._state = "idle"

    def record(self, signals_dict, ts):
        """Called from the trace listener with decoded {name: value} and frame timestamp."""
        if self._state != "recording":
            return
        with self._lock:
            for name, val in signals_dict.items():
                if self._filters is None or name in self._filters:
                    unit = signals_dict.get(name + "_unit", "")
                    self._rows.append((ts, name, val, unit))

    def record_entry(self, entry):
        """Convenience: pass a full trace entry dict (must have 'signals' and 'time')."""
        sigs = entry.get("signals")
        if not sigs:
            return
        ts = entry["time"]
        if self._state != "recording":
            return
        with self._lock:
            for name, val in sigs.items():
                if self._filters is None or name in self._filters:
                    self._rows.append((ts, name, val, ""))

    def status(self):
        with self._lock:
            return {
                "state": self._state,
                "label": self._label,
                "rows": len(self._rows),
                "started": self._started,
                "signals": sorted(self._filters) if self._filters is not None else None,
            }

    def to_csv(self):
        """Return the recorded rows as a CSV string (time, signal, value)."""
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["time", "signal", "value"])
        with self._lock:
            for ts, name, val, _unit in self._rows:
                writer.writerow([f"{ts:.6f}", name, val])
        return buf.getvalue()

    def to_csv_filtered(self, since=None, signals=None):
        """Return CSV filtered by timestamp and/or signal names.

        since   — include only rows with timestamp >= since (unix float)
        signals — set of signal names to include; None means all
        """
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["time", "signal", "value"])
        with self._lock:
            for ts, name, val, _unit in self._rows:
                if since is not None and ts < since:
                    continue
                if signals is not None and name not in signals:
                    continue
                writer.writerow([f"{ts:.6f}", name, val])
        return buf.getvalue()

    def row_count(self):
        with self._lock:
            return len(self._rows)

    def add_checkpoint(self, label):
        """Insert a timestamped marker. Returns the checkpoint dict."""
        label = (label or "").strip()
        if not label:
            raise ValueError("label is required")
        cp = {"label": label, "t": time.time()}
        with self._lock:
            self._checkpoints.append(cp)
        return cp

    def get_checkpoints(self):
        with self._lock:
            return list(self._checkpoints)

    def to_json(self):
        """Return all recorded rows as a JSON string.

        Format: {"label": ..., "started": ..., "rows": [{"t": ..., "signal": ..., "value": ...}]}
        """
        with self._lock:
            rows = [{"t": round(ts, 6), "signal": name, "value": val}
                    for ts, name, val, _ in self._rows]
            return json.dumps({
                "label": self._label,
                "started": self._started,
                "row_count": len(rows),
                "rows": rows,
            })

    def to_csv_between_checkpoints(self, from_label=None, to_label=None):
        """Return CSV rows between two checkpoint labels (inclusive on from, exclusive on to).

        from_label — start at the first checkpoint with this label; None means from the start
        to_label   — stop before the first checkpoint with this label that comes after from; None means to end
        Raises ValueError if a specified label is not found.
        """
        with self._lock:
            cps = list(self._checkpoints)
            rows = list(self._rows)

        t_from = None
        if from_label is not None:
            cp = next((c for c in cps if c["label"] == from_label), None)
            if cp is None:
                raise ValueError(f"checkpoint '{from_label}' not found")
            t_from = cp["t"]

        t_to = None
        if to_label is not None:
            start_search = t_from if t_from is not None else 0
            cp = next((c for c in cps if c["label"] == to_label and c["t"] >= start_search), None)
            if cp is None:
                raise ValueError(f"checkpoint '{to_label}' not found after '{from_label}'")
            t_to = cp["t"]

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["time", "signal", "value"])
        for ts, name, val, _ in rows:
            if t_from is not None and ts < t_from:
                continue
            if t_to is not None and ts >= t_to:
                continue
            writer.writerow([f"{ts:.6f}", name, val])
        return buf.getvalue()
