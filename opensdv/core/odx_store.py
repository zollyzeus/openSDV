"""In-process ODX/PDX database store."""
import threading
import uuid


class OdxStore:
    def __init__(self):
        self._dbs = {}  # odx_id -> {"id", "name", "db": OdxDatabase}
        self._lock = threading.Lock()

    def add(self, name, source):
        from opensdv.core.odx import parse_odx_d, parse_pdx
        lower = (name or "").lower()
        if lower.endswith(".pdx") or isinstance(source, (bytes, bytearray)):
            db = parse_pdx(source if isinstance(source, (bytes, bytearray)) else source.encode("utf-8"))
        else:
            db = parse_odx_d(source, name=name)
        odx_id = "odx_" + uuid.uuid4().hex[:6]
        entry = {"id": odx_id, "name": name, "db": db}
        with self._lock:
            self._dbs[odx_id] = entry
        return odx_id, entry

    def get(self, odx_id):
        with self._lock:
            return self._dbs.get(odx_id)

    def remove(self, odx_id):
        with self._lock:
            return self._dbs.pop(odx_id, None) is not None

    def list_all(self):
        with self._lock:
            return [{"id": e["id"], "name": e["name"],
                     "services": len(e["db"].services),
                     "dtcs": len(e["db"].dtcs)} for e in self._dbs.values()]

    def services(self, odx_id):
        entry = self.get(odx_id)
        if entry is None:
            return None
        return [s.summary() for s in entry["db"].services.values()]

    def dtcs(self, odx_id):
        entry = self.get(odx_id)
        if entry is None:
            return None
        return [d.summary() for d in entry["db"].dtcs.values()]

    def encode_request(self, odx_id, service_name, params):
        entry = self.get(odx_id)
        if entry is None:
            return None
        svc = entry["db"].services.get(service_name)
        if svc is None:
            raise KeyError(f"no service {service_name!r}")
        raw = svc.encode_request(params)
        return raw.hex()
