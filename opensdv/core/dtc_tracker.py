"""Runtime DTC (Diagnostic Trouble Code) tracker.

Stores DTCs observed from UDS 0x19 responses, manual injection, or ODX analysis.
Each entry: {code_hex, code_int, description, source, first_seen, last_seen, count}.
"""
import threading
import time


class DtcTracker:
    def __init__(self, max_history=1000):
        self._active = {}   # code_hex -> entry
        self._history = []  # list of event dicts
        self._max_history = max_history
        self._lock = threading.Lock()

    def observe(self, code, description="", source="manual"):
        code_int = int(code) if isinstance(code, int) else int(code, 0)
        code_hex = f"0x{code_int:04X}"
        now = time.time()
        with self._lock:
            existing = self._active.get(code_hex)
            if existing:
                existing["last_seen"] = now
                existing["count"] += 1
            else:
                entry = {"code_hex": code_hex, "code_int": code_int,
                         "description": description, "source": source,
                         "first_seen": now, "last_seen": now, "count": 1}
                self._active[code_hex] = entry
            event = {"code_hex": code_hex, "time": now, "source": source}
            self._history.append(event)
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history:]
        return code_hex

    def clear(self, code=None):
        with self._lock:
            if code is None:
                self._active.clear()
            else:
                code_int = int(code) if isinstance(code, int) else int(code, 0)
                self._active.pop(f"0x{code_int:04X}", None)

    def list_active(self):
        with self._lock:
            return list(self._active.values())

    def get_history(self, limit=100):
        with self._lock:
            return list(self._history[-limit:])

    def add_snapshot(self, code, snapshot_data):
        """Attach freeze-frame snapshot data to an active DTC."""
        code_int = int(code) if isinstance(code, int) else int(code, 0)
        code_hex = f"0x{code_int:04X}"
        with self._lock:
            entry = self._active.get(code_hex)
            if entry is None:
                return False
            entry.setdefault("snapshots", []).append({
                "time": time.time(), "data": snapshot_data
            })
        return True

    def summary(self):
        """Return counts grouped by source."""
        with self._lock:
            active = list(self._active.values())
        by_source = {}
        for e in active:
            by_source[e["source"]] = by_source.get(e["source"], 0) + 1
        return {
            "total_active": len(active),
            "by_source": by_source,
        }
