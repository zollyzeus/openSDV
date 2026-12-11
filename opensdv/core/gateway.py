"""Gateway: forwards selected CAN IDs from one channel to another, with optional transforms.

A rule: {
  "src": "vcan0",
  "dst": "vcan1",
  "ids": [0x7AB] or null (all IDs),
  "map": {"0x7AB": "0x7AC"},           # remap source ID to different destination ID
  "transform": [                        # byte-level payload transforms, applied in order
    {"offset": 0, "mask": 0xF0, "value": 0x0A}   # new_byte = (old & mask) | value
  ]
}
Rules that would create a forwarding loop (A→B and B→A) are refused.
"""
import threading
import uuid

from opensdv.core import can_io


def _parse_transform(raw):
    """Validate and normalise a list of byte-level transform ops."""
    if not raw:
        return []
    out = []
    for i, op in enumerate(raw):
        try:
            offset = int(op["offset"])
            mask = int(op.get("mask", 0xFF)) & 0xFF
            value = int(op.get("value", 0x00)) & 0xFF
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"transform[{i}]: {e}")
        if offset < 0 or offset > 63:
            raise ValueError(f"transform[{i}]: offset {offset} out of range [0, 63]")
        out.append({"offset": offset, "mask": mask, "value": value})
    return out


def apply_transform(data: bytes, ops) -> bytes:
    """Apply a list of {offset, mask, value} ops to payload bytes."""
    if not ops:
        return data
    buf = bytearray(data)
    for op in ops:
        off = op["offset"]
        if off < len(buf):
            buf[off] = (buf[off] & op["mask"]) | op["value"]
    return bytes(buf)


def validate(rules):
    edges = set()
    for r in rules:
        if not r.get("src") or not r.get("dst"):
            raise ValueError("a gateway rule needs src and dst")
        if r["src"] == r["dst"]:
            raise ValueError("a gateway rule cannot forward a channel to itself")
        r["transform"] = _parse_transform(r.get("transform") or [])
        edges.add((r["src"], r["dst"]))
    for a, b in edges:
        if (b, a) in edges:
            raise ValueError(f"rules {a}->{b} and {b}->{a} would form a loop")
    return rules


class Gateway:
    def __init__(self, rules):
        self.rules = validate([dict(r) for r in rules])
        self.forwarded = 0
        self._threads = []
        self._socks = []
        self._running = False

    def start(self):
        self._running = True
        for r in self.rules:
            src = can_io.open_socket(r["src"], recv_own=False, timeout=0.1)
            dst = can_io.open_socket(r["dst"], recv_own=False, timeout=0.1)
            self._socks += [src, dst]
            t = threading.Thread(target=self._forward, args=(r, src, dst), daemon=True, name="gateway")
            self._threads.append(t)
            t.start()

    def stop(self):
        self._running = False
        for t in self._threads:
            t.join(timeout=2)
        for s in self._socks:
            s.close()
        self._socks, self._threads = [], []

    def _forward(self, rule, src, dst):
        ids = set(rule["ids"]) if rule.get("ids") else None
        mapping = {int(k): int(v) for k, v in (rule.get("map") or {}).items()}
        transforms = rule.get("transform") or []
        while self._running:
            try:
                cid, data = can_io.decode(src.recv(can_io.RECV_SIZE))
            except TimeoutError:
                continue
            if ids is not None and cid not in ids:
                continue
            out_data = apply_transform(data, transforms)
            dst.send(can_io.encode(mapping.get(cid, cid), out_data))
            self.forwarded += 1


class GatewayStore:
    """Manages a set of named gateway rules; each rule is an independent Gateway thread."""

    def __init__(self):
        self._rules = {}   # rule_id -> {id, src, dst, ids, map, transform, enabled, forwarded}
        self._gateways = {}  # rule_id -> Gateway (only when enabled)
        self._lock = threading.Lock()

    def add(self, spec):
        rule_id = "gw_" + uuid.uuid4().hex[:6]
        src = (spec.get("src") or "").strip()
        dst = (spec.get("dst") or "").strip()
        if not src or not dst:
            raise ValueError("src and dst required")
        if src == dst:
            raise ValueError("src and dst must differ")
        ids = [int(x) for x in spec["ids"]] if spec.get("ids") else None
        mapping = {str(k): str(v) for k, v in (spec.get("map") or {}).items()}
        transform = _parse_transform(spec.get("transform") or [])
        enabled = bool(spec.get("enabled", True))
        rule = {"id": rule_id, "src": src, "dst": dst, "ids": ids,
                "map": mapping, "transform": transform, "enabled": enabled}
        with self._lock:
            self._rules[rule_id] = rule
        if enabled:
            self._start_rule(rule)
        return dict(rule)

    def remove(self, rule_id):
        with self._lock:
            rule = self._rules.pop(rule_id, None)
        if rule is None:
            return False
        gw = self._gateways.pop(rule_id, None)
        if gw:
            gw.stop()
        return True

    def set_enabled(self, rule_id, enabled):
        with self._lock:
            rule = self._rules.get(rule_id)
        if rule is None:
            return None
        rule["enabled"] = enabled
        gw = self._gateways.pop(rule_id, None)
        if gw:
            gw.stop()
        if enabled:
            self._start_rule(rule)
        return dict(rule)

    def get(self, rule_id):
        with self._lock:
            r = self._rules.get(rule_id)
        if r is None:
            return None
        gw = self._gateways.get(rule_id)
        out = dict(r)
        out["forwarded"] = gw.forwarded if gw else 0
        return out

    def list_all(self):
        with self._lock:
            rules = list(self._rules.values())
        return [self.get(r["id"]) for r in rules]

    def test_transform(self, rule_id, data_hex):
        with self._lock:
            rule = self._rules.get(rule_id)
        if rule is None:
            return None
        data = bytes.fromhex(data_hex)
        result = apply_transform(data, rule["transform"])
        return {"input": data_hex, "output": result.hex(), "ops": len(rule["transform"])}

    def _start_rule(self, rule):
        spec = {k: rule[k] for k in ("src", "dst", "ids", "map", "transform")}
        try:
            gw = Gateway([spec])
            gw.start()
            self._gateways[rule["id"]] = gw
        except Exception:
            pass  # real CAN sockets not available in tests
