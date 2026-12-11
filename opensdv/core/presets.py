"""Node presets: save and restore complete node configurations by name.

A preset captures the creation spec (name, role, channel, tx/rx messages, script)
for one or more nodes. Loading a preset creates new node instances from those specs
without affecting any currently running nodes.
"""
import time
import threading


def _node_to_spec(node):
    """Extract the creation spec from a Node instance (inverse of to_dict)."""
    d = node.to_dict()
    tx = []
    for item in d.get("tx_messages", []):
        if "message" in item:
            tx.append({"message": item["message"], "signals": item.get("signals", {}),
                       "period_ms": item["period_ms"], "brs": item.get("brs", False)})
        else:
            tx.append({"id": item["id"], "data": item.get("data", ""),
                       "period_ms": item["period_ms"], "brs": item.get("brs", False)})
    return {
        "name": d["name"],
        "role": d["role"],
        "channel": d["channel"],
        "canfd": d.get("canfd", False),
        "auto_start": d.get("auto_start", False),
        "tx_messages": tx,
        "rx_messages": d.get("rx_messages", []),
        "script": d.get("script"),
    }


class PresetStore:
    def __init__(self):
        self._presets = {}  # name → preset dict
        self._lock = threading.Lock()

    def save(self, name, nodes):
        """Snapshot the given Node instances under `name`. Overwrites any existing preset."""
        if not name or not name.strip():
            raise ValueError("preset name is required")
        if not nodes:
            raise ValueError("at least one node is required")
        preset = {
            "name": name,
            "created": time.time(),
            "nodes": [_node_to_spec(n) for n in nodes],
        }
        with self._lock:
            self._presets[name] = preset
        return preset

    def load(self, name, registry):
        """Create new nodes from a preset. Returns list of created Node instances."""
        with self._lock:
            preset = self._presets.get(name)
        if preset is None:
            raise KeyError(f"no preset named {name!r}")
        created = []
        for spec in preset["nodes"]:
            node = registry.create(
                spec["name"],
                tx_messages=spec.get("tx_messages"),
                role=spec.get("role", "ECU"),
                channel=spec.get("channel"),
                rx_messages=spec.get("rx_messages"),
                auto_start=bool(spec.get("auto_start", False)),
                canfd=bool(spec.get("canfd", False)),
            )
            script = spec.get("script")
            if script:
                node.set_script(script)
            created.append(node)
        return created

    def remove(self, name):
        with self._lock:
            if name not in self._presets:
                return False
            del self._presets[name]
        return True

    def get(self, name):
        with self._lock:
            return dict(self._presets[name]) if name in self._presets else None

    def list_all(self):
        with self._lock:
            return [{"name": p["name"], "created": p["created"],
                     "node_count": len(p["nodes"])}
                    for p in self._presets.values()]

    def diff(self, name_a, name_b):
        """Compare two presets. Returns {only_in_a, only_in_b, in_both} by node name."""
        with self._lock:
            pa = self._presets.get(name_a)
            pb = self._presets.get(name_b)
        if pa is None:
            raise KeyError(f"no preset named {name_a!r}")
        if pb is None:
            raise KeyError(f"no preset named {name_b!r}")
        names_a = {n["name"]: n for n in pa["nodes"]}
        names_b = {n["name"]: n for n in pb["nodes"]}
        only_a = [names_a[k] for k in names_a if k not in names_b]
        only_b = [names_b[k] for k in names_b if k not in names_a]
        in_both = []
        for k in names_a:
            if k in names_b:
                na, nb = names_a[k], names_b[k]
                changed_keys = [f for f in set(na) | set(nb) if na.get(f) != nb.get(f)]
                in_both.append({"name": k, "changed_fields": changed_keys,
                                 "a": na, "b": nb})
        return {"only_in_a": only_a, "only_in_b": only_b, "in_both": in_both}

    def merge(self, name, other_name, target=None):
        """Merge nodes from other_name into name (nodes with same name are overwritten
        by the other preset). Returns the resulting preset under target (or name)."""
        with self._lock:
            pa = self._presets.get(name)
            pb = self._presets.get(other_name)
        if pa is None:
            raise KeyError(f"no preset named {name!r}")
        if pb is None:
            raise KeyError(f"no preset named {other_name!r}")
        merged_map = {n["name"]: n for n in pa["nodes"]}
        for node in pb["nodes"]:
            merged_map[node["name"]] = node
        result_name = target or name
        result = {
            "name": result_name,
            "created": time.time(),
            "nodes": list(merged_map.values()),
        }
        with self._lock:
            self._presets[result_name] = result
        return result
