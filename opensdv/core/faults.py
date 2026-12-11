"""Fault injection on the transmit path: drop, delay or bit-corrupt frames matching a rule.

Rule: {"action": "drop" | "delay" | "corrupt" | "dropout", "id": 0x123 or null (all), "probability": 0..1,
       "delay_ms": int (delay), "bit": int (corrupt: payload bit index),
       "start_ms": int and "duration_ms": int (dropout: silence the ID for this window after arming)}
"""
import random
import threading
import time

ACTIONS = ("drop", "delay", "corrupt", "dropout")


class FaultInjector:
    def __init__(self, rng=None):
        self.rules = []
        self._lock = threading.Lock()
        self._rng = rng or random.Random()
        self.stats = {"dropped": 0, "delayed": 0, "corrupted": 0, "silenced": 0}
        self.armed_at = time.time()
        self._history = []   # list of {action, can_id, time}
        self._max_history = 1000

    def set_rules(self, rules):
        clean = []
        for r in rules:
            action = r.get("action")
            if action not in ACTIONS:
                raise ValueError(f"action must be one of {ACTIONS}")
            p = float(r.get("probability", 1.0))
            if not 0.0 <= p <= 1.0:
                raise ValueError("probability must be between 0 and 1")
            clean.append({"action": action, "id": None if r.get("id") is None else int(r["id"]),
                          "probability": p, "delay_ms": int(r.get("delay_ms", 0)), "bit": int(r.get("bit", 0)),
                          "start_ms": int(r.get("start_ms", 0)), "duration_ms": int(r.get("duration_ms", 0))})
        with self._lock:
            self.rules = clean
            self.armed_at = time.time()

    def export_rules(self):
        with self._lock:
            return [dict(r) for r in self.rules]

    def clear(self):
        with self._lock:
            self.rules = []

    def get_history(self, limit=100):
        with self._lock:
            return list(self._history[-limit:])

    def _record_event(self, action, can_id):
        event = {"action": action, "can_id": can_id,
                 "can_id_hex": f"0x{can_id:03X}" if can_id is not None else None,
                 "time": time.time()}
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

    def apply(self, can_id, data: bytes):
        """Returns (send, data, delay_seconds) for one outgoing frame."""
        with self._lock:
            rules = list(self.rules)
        send, delay, out = True, 0.0, data
        for r in rules:
            if r["id"] is not None and r["id"] != can_id:
                continue
            if r["action"] == "dropout":
                t = (time.time() - self.armed_at) * 1000.0
                if r["start_ms"] <= t < r["start_ms"] + r["duration_ms"]:
                    send = False
                    with self._lock:
                        self.stats["silenced"] += 1
                continue
            if self._rng.random() > r["probability"]:
                continue
            if r["action"] == "drop":
                send = False
                with self._lock:
                    self.stats["dropped"] += 1
                self._record_event("drop", can_id)
            elif r["action"] == "delay":
                delay += r["delay_ms"] / 1000.0
                with self._lock:
                    self.stats["delayed"] += 1
                self._record_event("delay", can_id)
            elif r["action"] == "corrupt" and out:
                buf = bytearray(out)
                bit = r["bit"] % (len(buf) * 8)
                buf[bit // 8] ^= 1 << (bit % 8)
                out = bytes(buf)
                with self._lock:
                    self.stats["corrupted"] += 1
                self._record_event("corrupt", can_id)
        return send, out, delay


INJECTOR = FaultInjector()
