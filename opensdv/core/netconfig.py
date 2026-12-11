"""CANoe-style network configuration: node list, simulated vs real, and single-writer enforcement.

A frame may only be written by the one party that owns its transmitter node in the active profile:
  - node mode "simulated", driver "panel"   -> tools/hil_can_server.py (control panel)
  - node mode "simulated", driver "e2e_sim" -> run_multi_node_e2e.py node simulation
  - node mode "real"                        -> hardware on the bus (Kvaser CAN box or Ethernet); never written by software
  - node mode "absent"                      -> not on the bus
A message-level override (node["messages"][name]) can hand one message to real hardware, e.g. the
head unit's HVACStatus coming from the UDOO over SOME/IP while the rest of HeadUnit is simulated.
Bus claims (claim_bus) stop two different profiles driving the same bus at once.
"""
import json
import os
import re
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "use_cases/cruise_control/02_network_db/network_config.json"
DEFAULT_DBC = DEFAULT_PATH.parent / "cruise_control.dbc"


class NetConfigError(Exception):
    pass


def dbc_senders(dbc_path=DEFAULT_DBC):
    """{can_id: (message_name, sender_node)} from BO_ lines."""
    out = {}
    for line in Path(dbc_path).read_text(errors="ignore").splitlines():
        m = re.match(r"BO_\s+(\d+)\s+(\w+)\s*:\s*\d+\s+(\w+)", line)
        if m:
            out[int(m.group(1))] = (m.group(2), m.group(3))
    return out


class NetConfig:
    def __init__(self, data, profile, dbc_path=DEFAULT_DBC):
        if profile not in data.get("profiles", {}):
            raise NetConfigError(f"unknown profile {profile!r}; have {sorted(data.get('profiles', {}))}")
        self.profile = profile
        self.buses = data.get("buses", {})
        p = data["profiles"][profile]
        self.bus = p["bus"]
        self.nodes = p["nodes"]
        self._senders = dbc_senders(dbc_path)

    def writer(self, can_id):
        """Who writes this frame: 'panel' | 'e2e_sim' | 'real' | 'absent' | 'qemu' | 'unknown'."""
        info = self._senders.get(int(can_id))
        if info is None:
            return "unknown"
        name, node = info
        n = self.nodes.get(node)
        if n is None:
            return "unknown"
        ov = (n.get("messages") or {}).get(name)
        if ov:
            if ov.get("mode") == "real":
                return "gateway" if ov.get("gateway") else "real"   # gateway: a bridge forwards the real node's data
            return ov.get("driver", "panel")
        if n["mode"] == "simulated":
            return n.get("driver", "panel")
        return n["mode"]

    def may_write(self, role, can_id):
        return self.writer(can_id) == role

    def simulated_by(self, role):
        return sorted(n for n, v in self.nodes.items() if v["mode"] == "simulated" and v.get("driver") == role)

    def table(self):
        rows = [f"profile {self.profile}  bus {self.bus}"]
        for n, v in self.nodes.items():
            extra = v.get("driver") or v.get("via") or ""
            tgt = v.get("target", "")
            rows.append(f"  {n:20s} {v['mode']:10s} {extra:10s} {tgt}")
            for m, o in (v.get("messages") or {}).items():
                rows.append(f"    - {m}: {o.get('mode')} via {o.get('via')} {o.get('target', '')}")
        return "\n".join(rows)


def load(profile, path=DEFAULT_PATH, dbc_path=DEFAULT_DBC):
    return NetConfig(json.loads(Path(path).read_text()), profile, dbc_path)


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def claim_bus(bus, profile, role, lock_dir="/tmp"):
    """Record that `role` drives `bus` under `profile`. Raises if another live process holds the bus
    under a different profile (e.g. the SIL node simulation on the bus that feeds the HIL cluster)."""
    lock = Path(lock_dir) / f"opensdv_bus_{bus}.json"
    if lock.exists():
        try:
            cur = json.loads(lock.read_text())
        except ValueError:
            cur = {}
        if cur.get("pid") and cur["pid"] != os.getpid() and _alive(cur["pid"]) and cur.get("profile") != profile:
            raise NetConfigError(
                f"bus {bus} is already driven by profile '{cur.get('profile')}' ({cur.get('role')}, pid {cur['pid']}); "
                f"'{profile}' would double-write it. Use the profile's own bus or stop the other.")
    lock.write_text(json.dumps({"pid": os.getpid(), "profile": profile, "role": role}))
    return lock


if __name__ == "__main__":
    import sys
    for prof in (sys.argv[1:] or ["hil", "sil"]):
        print(load(prof).table())
