"""Signal alert rules: threshold (min/max) and stale-signal detection.

A rule fires when:
  - value < min  → kind "low"
  - value > max  → kind "high"
  - no update for stale_s seconds → kind "stale"

An alert is *active* while the condition is still true (hysteresis: it clears
automatically when the signal next satisfies the rule or is removed).
"""
import threading
import time
import uuid
from collections import deque


def _validate(spec):
    signal = (spec.get("signal") or "").strip()
    if not signal:
        raise ValueError("signal name is required")
    lo = spec.get("min")
    hi = spec.get("max")
    stale = spec.get("stale_s")
    if lo is None and hi is None and stale is None:
        raise ValueError("at least one of min, max, stale_s is required")
    if lo is not None:
        lo = float(lo)
    if hi is not None:
        hi = float(hi)
        if lo is not None and hi < lo:
            raise ValueError("max must be >= min")
    if stale is not None:
        stale = float(stale)
        if stale <= 0:
            raise ValueError("stale_s must be positive")
    label = (spec.get("label") or "").strip() or None
    webhook_url = (spec.get("webhook_url") or "").strip() or None
    return {"signal": signal, "min": lo, "max": hi, "stale_s": stale,
            "enabled": bool(spec.get("enabled", True)), "label": label,
            "webhook_url": webhook_url}


_HISTORY_MAXLEN = 500


class AlertStore:
    def __init__(self):
        self._rules = {}          # rule_id → rule dict
        self._active = {}         # rule_id → active event dict (present only while firing)
        self._last_seen = {}      # signal_name → (value, timestamp)
        self._history = deque(maxlen=_HISTORY_MAXLEN)   # all fired events, newest at right
        self._suppressed = {}     # signal_name → expiry timestamp
        self._lock = threading.Lock()
        self._stale_thread = threading.Thread(target=self._stale_loop, daemon=True, name="alert-stale")
        self._stale_thread.start()

    # ---- rule CRUD -----------------------------------------------------------

    def add(self, spec):
        rule = _validate(spec)
        rule["id"] = uuid.uuid4().hex[:8]
        with self._lock:
            self._rules[rule["id"]] = rule
        return rule

    def remove(self, rule_id):
        with self._lock:
            if rule_id not in self._rules:
                return False
            del self._rules[rule_id]
            self._active.pop(rule_id, None)
        return True

    def list_rules(self):
        with self._lock:
            return list(self._rules.values())

    def export_rules(self):
        """Return all rules as portable dicts (id stripped, suitable for re-import)."""
        with self._lock:
            return [
                {k: v for k, v in rule.items() if k != "id"}
                for rule in self._rules.values()
            ]

    def import_rules(self, specs):
        """Bulk-create rules from a list of spec dicts. Returns {imported, errors}.

        Processes all entries; per-item errors do not abort the batch.
        """
        imported = 0
        errors = []
        for spec in specs:
            try:
                self.add(spec)
                imported += 1
            except (ValueError, TypeError) as e:
                errors.append({"spec": spec, "error": str(e)})
        return {"imported": imported, "errors": errors}

    def set_enabled(self, rule_id, enabled):
        """Enable or disable a rule without removing it. Returns False if not found."""
        with self._lock:
            rule = self._rules.get(rule_id)
            if rule is None:
                return False
            rule["enabled"] = bool(enabled)
            if not enabled:
                self._active.pop(rule_id, None)
        return True

    def get_active(self):
        with self._lock:
            return list(self._active.values())

    def suppress(self, signal, duration_s):
        """Suppress all alert checks for `signal` for `duration_s` seconds."""
        if not signal or not signal.strip():
            raise ValueError("signal name is required")
        duration_s = float(duration_s)
        if duration_s <= 0:
            raise ValueError("duration_s must be positive")
        expiry = time.time() + duration_s
        with self._lock:
            self._suppressed[signal] = expiry
        return {"signal": signal, "expires_at": expiry, "duration_s": duration_s}

    def clear_suppression(self, signal):
        """Remove a suppression before it expires. Returns False if not suppressed."""
        with self._lock:
            return self._suppressed.pop(signal, None) is not None

    def get_suppressed(self):
        """Return active (not yet expired) suppressions with remaining seconds."""
        now = time.time()
        with self._lock:
            # evict expired entries
            expired = [s for s, exp in self._suppressed.items() if exp <= now]
            for s in expired:
                del self._suppressed[s]
            return [{"signal": s, "expires_at": exp, "remaining_s": round(exp - now, 2)}
                    for s, exp in self._suppressed.items()]

    def _is_suppressed(self, signal):
        """Return True if signal is currently suppressed (caller may hold lock)."""
        exp = self._suppressed.get(signal)
        if exp is None:
            return False
        if time.time() >= exp:
            del self._suppressed[signal]
            return False
        return True

    def ack(self, rule_id):
        """Acknowledge an active alert. Returns False if not active or not found."""
        with self._lock:
            evt = self._active.get(rule_id)
            if evt is None:
                return False
            evt["acked"] = True
            evt["acked_at"] = time.time()
        return True

    def summary(self):
        """Return aggregate alert statistics."""
        from collections import Counter
        with self._lock:
            total = len(self._rules)
            enabled = sum(1 for r in self._rules.values() if r.get("enabled", True))
            active = len(self._active)
            hist = list(self._history)
        counts = Counter(e["signal"] for e in hist)
        top = counts.most_common(1)
        return {
            "total_rules": total,
            "enabled_rules": enabled,
            "currently_active": active,
            "total_fired": len(hist),
            "most_triggered_signal": top[0][0] if top else None,
            "most_triggered_count": top[0][1] if top else 0,
        }

    def get_history(self, limit=100):
        """Return up to `limit` most-recently fired alert events, newest first."""
        with self._lock:
            items = list(self._history)
        return list(reversed(items))[:limit]

    # ---- evaluation ----------------------------------------------------------

    def check(self, signal_name, value, ts):
        """Called from the trace listener after a signal value is decoded."""
        fired = []
        with self._lock:
            self._last_seen[signal_name] = (value, ts)
            if self._is_suppressed(signal_name):
                return
            for rule_id, rule in self._rules.items():
                if not rule["enabled"] or rule["signal"] != signal_name:
                    continue
                kind = None
                threshold = None
                if rule["min"] is not None and value < rule["min"]:
                    kind, threshold = "low", rule["min"]
                elif rule["max"] is not None and value > rule["max"]:
                    kind, threshold = "high", rule["max"]
                if kind:
                    if rule_id not in self._active:
                        evt = {"rule_id": rule_id, "signal": signal_name, "kind": kind,
                               "value": value, "threshold": threshold, "time": ts}
                        self._active[rule_id] = evt
                        self._history.append(evt)
                        fired.append(evt)
                else:
                    self._active.pop(rule_id, None)
        for evt in fired:
            from opensdv.core import events
            events.emit("alert", evt)

    def _stale_loop(self):
        while True:
            time.sleep(1.0)
            now = time.time()
            fired = []
            with self._lock:
                for rule_id, rule in self._rules.items():
                    if not rule["enabled"] or rule["stale_s"] is None:
                        continue
                    sig = rule["signal"]
                    seen = self._last_seen.get(sig)
                    if seen is None:
                        continue
                    _, last_ts = seen
                    if now - last_ts >= rule["stale_s"] and rule_id not in self._active:
                        evt = {"rule_id": rule_id, "signal": sig, "kind": "stale",
                               "value": None, "threshold": rule["stale_s"], "time": now}
                        self._active[rule_id] = evt
                        self._history.append(evt)
                        fired.append(evt)
                    elif seen is not None and (now - seen[1]) < rule["stale_s"]:
                        self._active.pop(rule_id, None)
            for evt in fired:
                from opensdv.core import events
                events.emit("alert", evt)
