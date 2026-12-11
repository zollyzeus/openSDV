"""System variables: named values shared by scripts, the platform and the UI. Changes are pushed over SocketIO."""
import json
import threading
import time
from pathlib import Path

from opensdv.core import events

_PERSIST_PATH = Path.home() / ".opensdv" / "sysvars.json"


class SysVars:
    def __init__(self):
        self.values = {}
        self._lock = threading.Lock()
        self._load()

    def _load(self):
        try:
            raw = json.loads(_PERSIST_PATH.read_text(encoding="utf-8"))
            with self._lock:
                for name, entry in raw.items():
                    if isinstance(entry, dict) and "value" in entry:
                        self.values[name] = entry
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            pass

    def _save(self):
        try:
            _PERSIST_PATH.parent.mkdir(parents=True, exist_ok=True)
            with self._lock:
                snap = dict(self.values)
            _PERSIST_PATH.write_text(json.dumps(snap, indent=2), encoding="utf-8")
        except OSError:
            pass

    def get(self, name, default=None):
        with self._lock:
            entry = self.values.get(name)
        return default if entry is None else entry["value"]

    def set(self, name, value):
        with self._lock:
            entry = {"name": name, "value": value, "time": time.time()}
            self.values[name] = entry
        events.emit("sysvar", entry)
        self._save()
        return entry

    def snapshot(self):
        with self._lock:
            return dict(self.values)
