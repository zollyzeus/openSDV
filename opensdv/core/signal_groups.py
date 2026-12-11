"""Named groups of signals for bulk snapshot and dashboard use."""
import secrets
import threading
import time


class SignalGroupStore:
    def __init__(self):
        self._groups = {}
        self._lock = threading.Lock()

    def add(self, spec):
        name = (spec.get("name") or "").strip()
        if not name:
            raise ValueError("name is required")
        signals = spec.get("signals")
        if not signals or not isinstance(signals, list):
            raise ValueError("signals must be a non-empty list")
        signals = [s for s in signals if isinstance(s, str) and s.strip()]
        if not signals:
            raise ValueError("signals list must contain at least one non-empty name")
        group = {
            "id": "grp_" + secrets.token_hex(4),
            "name": name,
            "signals": signals,
            "created": time.time(),
        }
        with self._lock:
            self._groups[group["id"]] = group
        return group

    def get(self, group_id):
        with self._lock:
            return self._groups.get(group_id)

    def remove(self, group_id):
        with self._lock:
            if group_id not in self._groups:
                return False
            del self._groups[group_id]
        return True

    def update(self, group_id, patch):
        """Update a group's name and/or signal list.

        patch keys (all optional):
          name    — replace the group name
          signals — replace the entire signal list
          add     — append signal names to the existing list
          remove  — remove signal names from the existing list

        Returns the updated group dict or None if not found.
        Raises ValueError if the resulting signal list would be empty.
        """
        with self._lock:
            group = self._groups.get(group_id)
            if group is None:
                return None
            if "name" in patch:
                new_name = (patch["name"] or "").strip()
                if not new_name:
                    raise ValueError("name must not be empty")
                group["name"] = new_name
            if "signals" in patch:
                sigs = [s for s in (patch["signals"] or []) if isinstance(s, str) and s.strip()]
                if not sigs:
                    raise ValueError("signals list must contain at least one non-empty name")
                group["signals"] = sigs
            else:
                current = list(group["signals"])
                for s in patch.get("add") or []:
                    if isinstance(s, str) and s.strip() and s not in current:
                        current.append(s)
                remove_set = {s for s in (patch.get("remove") or []) if isinstance(s, str)}
                current = [s for s in current if s not in remove_set]
                if not current:
                    raise ValueError("signals list must contain at least one non-empty name")
                group["signals"] = current
            return dict(group)

    def list_all(self):
        with self._lock:
            return list(self._groups.values())
