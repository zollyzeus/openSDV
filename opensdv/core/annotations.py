"""Signal annotations: attach human-readable metadata to signal names.

Each annotation holds:
  description  — free-text string
  unit         — override unit string (falls back to DBC unit when absent)
  min_nominal  — expected lower bound (for documentation; not an alert rule)
  max_nominal  — expected upper bound

Annotations are keyed by signal name and stored in memory (lost on restart
unless the config file re-applies them).
"""
import threading


class AnnotationStore:
    def __init__(self):
        self._store = {}          # signal_name -> annotation dict
        self._lock = threading.Lock()

    def set(self, name, spec):
        """Create or replace an annotation for `name`. Returns the stored dict."""
        if not name or not name.strip():
            raise ValueError("signal name is required")
        ann = {"signal": name}
        description = spec.get("description")
        if description is not None:
            ann["description"] = str(description)
        unit = spec.get("unit")
        if unit is not None:
            ann["unit"] = str(unit)
        for key in ("min_nominal", "max_nominal"):
            val = spec.get(key)
            if val is not None:
                try:
                    ann[key] = float(val)
                except (TypeError, ValueError):
                    raise ValueError(f"{key} must be a number")
        if not any(k in ann for k in ("description", "unit", "min_nominal", "max_nominal")):
            raise ValueError("at least one of description, unit, min_nominal, max_nominal is required")
        with self._lock:
            existing = dict(self._store.get(name, {}))
            existing.update(ann)
            self._store[name] = existing
        return dict(self._store[name])

    def get(self, name):
        """Return annotation dict for `name`, or None if not set."""
        with self._lock:
            entry = self._store.get(name)
            return dict(entry) if entry else None

    def remove(self, name):
        """Delete annotation for `name`. Returns True if it existed."""
        with self._lock:
            return self._store.pop(name, None) is not None

    def list_all(self):
        with self._lock:
            return [dict(v) for v in self._store.values()]

    def bulk_set(self, specs):
        """Apply a list of annotation specs. Returns {imported: N, errors: [{name, error}]}.

        Processes all entries; per-item errors do not abort the batch.
        Each spec must have a 'name' key plus at least one annotation field.
        """
        imported = 0
        errors = []
        for spec in specs:
            name = (spec.get("name") or "").strip()
            if not name:
                errors.append({"name": spec.get("name", ""), "error": "signal name is required"})
                continue
            try:
                self.set(name, spec)
                imported += 1
            except ValueError as e:
                errors.append({"name": name, "error": str(e)})
        return {"imported": imported, "errors": errors}

    def enrich(self, snapshot):
        """Return a copy of snapshot with annotation fields merged into each entry."""
        with self._lock:
            anns = dict(self._store)
        result = {}
        for sig_name, entry in snapshot.items():
            ann = anns.get(sig_name)
            if ann:
                entry = dict(entry)
                if "description" in ann:
                    entry["description"] = ann["description"]
                if "unit" in ann and not entry.get("unit"):
                    entry["unit"] = ann["unit"]
                if "min_nominal" in ann:
                    entry["min_nominal"] = ann["min_nominal"]
                if "max_nominal" in ann:
                    entry["max_nominal"] = ann["max_nominal"]
            result[sig_name] = entry
        return result
