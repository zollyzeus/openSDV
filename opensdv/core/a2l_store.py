"""In-process A2L database store."""
import threading
import uuid


class A2LStore:
    def __init__(self):
        self._dbs = {}  # a2l_id -> {"id", "name", "variables": dict}
        self._lock = threading.Lock()

    def add(self, name, text):
        from opensdv.core.a2l import parse_with_skips
        variables, skipped = parse_with_skips(text)
        a2l_id = "a2l_" + uuid.uuid4().hex[:6]
        entry = {"id": a2l_id, "name": name, "variables": variables, "skipped": skipped}
        with self._lock:
            self._dbs[a2l_id] = entry
        return a2l_id, entry

    def get(self, a2l_id):
        with self._lock:
            return self._dbs.get(a2l_id)

    def remove(self, a2l_id):
        with self._lock:
            return self._dbs.pop(a2l_id, None) is not None

    def list_all(self):
        with self._lock:
            return [{"id": e["id"], "name": e["name"],
                     "variable_count": len(e["variables"])} for e in self._dbs.values()]

    def measurements(self, a2l_id):
        entry = self.get(a2l_id)
        if entry is None:
            return None
        return [{"name": k, "kind": v.get("kind", "MEASUREMENT"),
                 "address": hex(v["address"]) if v.get("address") else None,
                 "dtype": v.get("dtype")}
                for k, v in entry["variables"].items()
                if v.get("kind", "MEASUREMENT") == "MEASUREMENT"]

    def characteristics(self, a2l_id):
        entry = self.get(a2l_id)
        if entry is None:
            return None
        return [{"name": k, "kind": v.get("kind"),
                 "address": hex(v["address"]) if v.get("address") else None,
                 "dtype": v.get("dtype")}
                for k, v in entry["variables"].items()
                if v.get("kind") == "CHARACTERISTIC"]
