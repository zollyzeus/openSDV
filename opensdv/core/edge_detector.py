"""Edge detector: fires events when a signal crosses a threshold in a given direction.

Each rule specifies:
  signal    — signal name
  threshold — the crossing value
  direction — "rising" (value crosses threshold from below) or "falling" (from above)

When a signal satisfies the condition, an "edge" event is emitted with rule details.
"""
import threading
import uuid
from collections import deque


class EdgeDetectorStore:
    def __init__(self):
        self._rules = {}       # rule_id -> rule dict
        self._last_val = {}    # signal_name -> last known value
        self._edge_history = deque(maxlen=500)
        self._lock = threading.Lock()

    def add(self, spec):
        signal = (spec.get("signal") or "").strip()
        if not signal:
            raise ValueError("signal is required")
        direction = (spec.get("direction") or "rising").lower()
        if direction not in ("rising", "falling"):
            raise ValueError("direction must be 'rising' or 'falling'")
        try:
            threshold = float(spec["threshold"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("threshold must be a number")
        rule = {
            "id": uuid.uuid4().hex[:8],
            "signal": signal,
            "threshold": threshold,
            "direction": direction,
            "enabled": bool(spec.get("enabled", True)),
        }
        with self._lock:
            self._rules[rule["id"]] = rule
        return rule

    def remove(self, rule_id):
        with self._lock:
            if rule_id not in self._rules:
                return False
            del self._rules[rule_id]
        return True

    def list_rules(self):
        with self._lock:
            return list(self._rules.values())

    def get_history(self, limit=100):
        with self._lock:
            return list(self._edge_history)[-limit:][::-1]

    def on_signal(self, name, value):
        """Called by the trace listener chain for each decoded signal value."""
        fired = []
        with self._lock:
            prev = self._last_val.get(name)
            self._last_val[name] = value
            if prev is None:
                return
            for rule in self._rules.values():
                if not rule["enabled"] or rule["signal"] != name:
                    continue
                t = rule["threshold"]
                d = rule["direction"]
                crossed = (d == "rising" and prev < t <= value) or \
                          (d == "falling" and prev > t >= value)
                if crossed:
                    evt = {"rule_id": rule["id"], "signal": name, "direction": d,
                           "threshold": t, "from_value": prev, "to_value": value}
                    self._edge_history.append(evt)
                    fired.append(evt)
        for evt in fired:
            from opensdv.core import events
            events.emit("edge", evt)
