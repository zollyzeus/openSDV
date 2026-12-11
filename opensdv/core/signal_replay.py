"""Signal CSV replay: inject recorded signal values back into the signal store at their
original timestamps, scaled by a speed factor.

CSV format (same as SignalRecorder.to_csv):
  time,signal,value
  1700000000.123,RPM,3000.0
  ...

Times are treated as relative offsets from the first row; wall-clock sleep is
(delta / speed).  The replay runs in a daemon thread and pushes each value directly
into the signal store, then fires a signal_update SocketIO event.
"""
import csv
import io
import threading
import time


class SignalReplay:
    def __init__(self):
        self._lock = threading.Lock()
        self._state = "idle"   # idle | playing | done
        self._total = 0
        self._sent = 0
        self._speed = 1.0
        self._thread = None
        self._stop_flag = threading.Event()

    # ── public API ────────────────────────────────────────────────────────────

    def start(self, csv_text, speed=1.0, signals_store=None, emit_fn=None):
        """Parse csv_text and start replay. Stops any running replay first."""
        rows = _parse_csv(csv_text)
        if not rows:
            raise ValueError("CSV contains no playable rows")
        speed = float(speed)
        if speed <= 0:
            raise ValueError("speed must be positive")
        self._stop()
        with self._lock:
            self._total = len(rows)
            self._sent = 0
            self._speed = speed
            self._state = "playing"
            self._stop_flag.clear()
        self._thread = threading.Thread(
            target=self._run, args=(rows, speed, signals_store, emit_fn),
            daemon=True, name="signal-replay")
        self._thread.start()

    def stop(self):
        self._stop()

    def status(self):
        with self._lock:
            return {"state": self._state, "total": self._total,
                    "sent": self._sent, "speed": self._speed}

    # ── internals ─────────────────────────────────────────────────────────────

    def _stop(self):
        self._stop_flag.set()
        t = self._thread
        if t and t.is_alive():
            t.join(timeout=2.0)
        with self._lock:
            if self._state == "playing":
                self._state = "idle"

    def _run(self, rows, speed, signals_store, emit_fn):
        base_ts = rows[0][0]
        wall_start = time.time()
        for ts, signal, value in rows:
            if self._stop_flag.is_set():
                break
            offset = (ts - base_ts) / speed
            wake_at = wall_start + offset
            delay = wake_at - time.time()
            if delay > 0:
                self._stop_flag.wait(delay)
            if self._stop_flag.is_set():
                break
            now = time.time()
            if signals_store is not None:
                with signals_store._lock:
                    signals_store.latest[signal] = {
                        "value": value, "unit": "", "message": "replay", "time": now}
                    s = signals_store._stats.get(signal)
                    if s is None:
                        signals_store._stats[signal] = {"min": value, "max": value,
                                                        "sum": value, "count": 1}
                    else:
                        if value < s["min"]: s["min"] = value
                        if value > s["max"]: s["max"] = value
                        s["sum"] += value
                        s["count"] += 1
            if emit_fn is not None:
                emit_fn("signal_update", {"signals": {signal: {"value": value, "unit": "",
                                                               "message": "replay", "time": now}}})
            with self._lock:
                self._sent += 1
        with self._lock:
            if not self._stop_flag.is_set():
                self._state = "done"
            elif self._state == "playing":
                self._state = "idle"


def _parse_csv(text):
    """Return list of (timestamp_float, signal_name, value_float), sorted by time."""
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        try:
            rows.append((float(row["time"]), row["signal"].strip(), float(row["value"])))
        except (KeyError, ValueError):
            continue
    rows.sort(key=lambda r: r[0])
    return rows
