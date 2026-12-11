"""Cross-channel signal routing: forward decoded signals from one channel to another
as synthetic trace entries. Optional signal rename via transform dict.

Rule: {src_channel, signal, dst_channel, rename?}
"""
import threading
import uuid


class RoutingStore:
    def __init__(self):
        self._rules = {}  # rule_id -> rule dict
        self._lock = threading.Lock()

    def add(self, spec):
        src = (spec.get("src_channel") or "").strip()
        sig = (spec.get("signal") or "").strip()
        dst = (spec.get("dst_channel") or "").strip()
        if not src or not dst:
            raise ValueError("src_channel and dst_channel required")
        if src == dst:
            raise ValueError("src_channel and dst_channel must differ")
        rule_id = "rt_" + uuid.uuid4().hex[:6]
        rule = {"id": rule_id, "src_channel": src, "signal": sig or None,
                "dst_channel": dst, "rename": spec.get("rename") or None,
                "enabled": bool(spec.get("enabled", True)), "forwarded": 0}
        with self._lock:
            self._rules[rule_id] = rule
        return dict(rule)

    def remove(self, rule_id):
        with self._lock:
            return self._rules.pop(rule_id, None) is not None

    def get(self, rule_id):
        with self._lock:
            r = self._rules.get(rule_id)
        return dict(r) if r else None

    def list_all(self):
        with self._lock:
            return [dict(r) for r in self._rules.values()]

    def set_enabled(self, rule_id, enabled):
        with self._lock:
            rule = self._rules.get(rule_id)
            if rule is None:
                return None
            rule["enabled"] = enabled
        return dict(rule)

    def route(self, entry, channels):
        """Call from the trace listener chain; forward matching entries to dst_channel."""
        channel = entry.get("channel")
        signals = entry.get("signals") or {}
        with self._lock:
            rules = [r for r in self._rules.values() if r["enabled"]]
        for rule in rules:
            if rule["src_channel"] != channel:
                continue
            sig_filter = rule["signal"]
            for sig_name, val in signals.items():
                if sig_filter and sig_filter != sig_name:
                    continue
                out_name = rule["rename"] or sig_name
                dst_entry = dict(entry)
                dst_entry["channel"] = rule["dst_channel"]
                dst_entry["signals"] = {out_name: val}
                try:
                    channels.dispatch(rule["dst_channel"], dst_entry)
                    rule["forwarded"] += 1
                except Exception:
                    pass
