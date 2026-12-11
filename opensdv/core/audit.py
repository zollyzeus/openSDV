"""Audit log: append-only record of significant platform actions.

Each entry stores the action name, actor (token sub / "system"), details dict, and timestamp.
"""
import threading
import time
import uuid
from collections import deque

_MAXLEN = 1000


class AuditLog:
    def __init__(self):
        self._entries = deque(maxlen=_MAXLEN)
        self._lock = threading.Lock()

    def record(self, action, actor="system", details=None):
        """Append a new audit entry. Returns the entry dict."""
        entry = {
            "id": uuid.uuid4().hex[:8],
            "time": time.time(),
            "action": action,
            "actor": actor,
            "details": details or {},
        }
        with self._lock:
            self._entries.append(entry)
        return entry

    def query(self, limit=100, since=None, action=None):
        """Return entries newest-first.

        limit  — max number of entries to return
        since  — include only entries with time >= since (unix float)
        action — filter by action name substring (case-insensitive)
        """
        with self._lock:
            items = list(self._entries)
        items.reverse()
        if since is not None:
            items = [e for e in items if e["time"] >= since]
        if action:
            action_lower = action.lower()
            items = [e for e in items if action_lower in e["action"].lower()]
        return items[:limit]
