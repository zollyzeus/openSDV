"""Platform event log: bounded buffer, filterable by level, pushed to UIs."""
import threading
import time
from collections import deque

import opensdv.core.events as events

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class EventLog:
    def __init__(self, maxlen=5000):
        self.entries = deque(maxlen=maxlen)
        self._seq = 0
        self._lock = threading.Lock()

    def add(self, message, level="INFO", source="platform"):
        if level not in LEVELS:
            raise ValueError(f"level must be one of {LEVELS}")
        with self._lock:
            entry = {"seq": self._seq, "time": time.time(), "level": level, "source": source, "message": message}
            self._seq += 1
            self.entries.append(entry)
        events.emit("log", entry)
        return entry

    def query(self, level=None, limit=200, since=None):
        with self._lock:
            items = [e for e in self.entries if (level is None or e["level"] == level)
                     and (since is None or e["seq"] > since)]
        return items[-limit:]
