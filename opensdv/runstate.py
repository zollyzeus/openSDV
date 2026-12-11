"""Persistent running state: which vECUs and CAN nodes were running, and which of them come back on restart.

The snapshot file (RUNTIME_DIR/state/running.json) is rewritten on every REST change to running state or
auto-start. Each entry carries its full definition, because vECU and node IDs are generated per process:
on restart the item is recreated (same ID) and started only if it was running AND has auto_start set.

Failures never stop the service. A restore that fails (missing binary, Renode not installed, DBC message
gone) is logged, and the item stays "wanted" in the snapshot, so a later restart retries it. Stopping or
deleting the item clears that intent.
"""
import json
import os
import threading
import time
from pathlib import Path

from opensdv.config import RUNTIME_DIR

FORMAT = "opensdv-running-state"
VERSION = 1
STATE_FILE = RUNTIME_DIR / "state" / "running.json"


def _ecu_config(config):
    """The resolved framebuffer address is set at start, so it is not stored."""
    config = dict(config or {})
    if isinstance(config.get("display"), dict):
        config["display"] = {k: v for k, v in config["display"].items() if k != "address"}
    return config


class RunState:
    def __init__(self, path=STATE_FILE):
        self.path = Path(path)
        self.project = None  # name of the last project imported on this platform, if any
        self.wanted = {}  # item id -> record, for items to bring back (kept until stopped or deleted)
        self.last_restore = []  # [{"id", "name", "kind", "ok", "error"}] from the last restore
        self._lock = threading.Lock()

    # ---- snapshot file -----------------------------------------------------------------------
    def read(self):
        try:
            doc = json.loads(self.path.read_text())
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as e:
            self._log(f"running-state file unreadable, ignored: {e}", "WARNING")
            return None
        if not isinstance(doc, dict) or doc.get("format") != FORMAT:
            self._log("running-state file has an unknown format, ignored", "WARNING")
            return None
        return doc

    def _write(self, doc):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, indent=2))
        os.replace(tmp, self.path)  # atomic: a crash never leaves a half-written snapshot

    def snapshot(self, vecus, registry):
        """The current state as a document. Wanted items that are not live (restore failed) are kept."""
        vecu_recs, node_recs = {}, {}
        for ecu in vecus.ecus.values():
            running = ecu.target is not None and ecu.target.running()
            if ecu.id in self.wanted:
                running = True
            vecu_recs[ecu.id] = {"id": ecu.id, "name": ecu.name, "platform": ecu.platform,
                                 "binary_id": ecu.binary_id, "config": _ecu_config(ecu.config),
                                 "auto_start": bool(ecu.auto_start), "running": running}
        for node in registry.nodes.values():
            d = node.to_dict()
            running = node.status == "running" or node.id in self.wanted
            node_recs[node.id] = {"id": node.id, "name": node.name, "role": node.role, "channel": node.channel,
                                  "tx_messages": d["tx_messages"], "auto_start": bool(node.auto_start),
                                  "running": running}
        for item_id, rec in self.wanted.items():  # wanted but not live, e.g. its binary was removed
            if item_id not in vecu_recs and item_id not in node_recs:
                target = vecu_recs if rec["kind"] == "vecu" else node_recs
                target[item_id] = {k: v for k, v in rec.items() if k != "kind"}
        return {"format": FORMAT, "version": VERSION, "saved": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "project": self.project, "vecus": list(vecu_recs.values()), "nodes": list(node_recs.values())}

    def save(self, vecus, registry):
        """Rewrite the snapshot after a running-state change. Never raises: a failed write is logged."""
        with self._lock:
            try:
                self._write(self.snapshot(vecus, registry))
                return True
            except OSError as e:
                self._log(f"running state could not be saved: {e}", "WARNING")
                return False

    def forget(self, item_id):
        """The user stopped or deleted the item: it is no longer wanted after a restart."""
        self.wanted.pop(item_id, None)

    def reset_wanted(self):
        """A project import replaces the configuration, so the old wanted items no longer apply."""
        self.wanted.clear()

    def set_project(self, name):
        self.project = name or None

    # ---- restore on startup ------------------------------------------------------------------
    def prepare(self):
        """Read the snapshot before anything is saved, and return the plan: items running AND auto_start.
        Every planned item becomes wanted immediately, so a save during the restore keeps it."""
        doc = self.read()
        if doc is None:
            return []
        self.project = doc.get("project")
        plan = []
        for kind, key in (("node", "nodes"), ("vecu", "vecus")):  # nodes first: they do not wait for vECU boots
            for rec in doc.get(key, []):
                if rec.get("running") and rec.get("auto_start") and rec.get("id"):
                    plan.append({**rec, "kind": kind})
                    self.wanted[rec["id"]] = {**rec, "kind": kind}
        return plan

    def execute(self, plan, vecus, registry):
        """Recreate and start each planned item. Each failure is logged and recorded; nothing is raised."""
        self.last_restore = []
        for item in plan:
            name = item.get("name", "?")
            try:
                if item["kind"] == "vecu":
                    ecu = vecus.create(name, item["platform"], item["binary_id"], item.get("config"),
                                       ecu_id=item["id"], auto_start=True)
                    vecus.start(ecu.id)
                else:
                    node = registry.create(name, item.get("tx_messages"), item.get("role", "ECU"),
                                           channel=item.get("channel"), node_id=item["id"], auto_start=True)
                    node.start()
                self.last_restore.append({"id": item["id"], "name": name, "kind": item["kind"], "ok": True,
                                          "error": None})
                self._log(f"restored {item['kind']} {name} ({item['id']})", "INFO")
            except Exception as e:  # any failure is reported, never fatal to the service
                self.last_restore.append({"id": item["id"], "name": name, "kind": item["kind"], "ok": False,
                                          "error": str(e)})
                self._log(f"could not restore {item['kind']} {name} ({item['id']}): {e}", "ERROR")
        return self.last_restore

    def describe(self):
        doc = self.read() or {}
        return {"file": str(self.path), "exists": self.path.exists(), "saved": doc.get("saved"),
                "project": self.project, "vecus": doc.get("vecus", []), "nodes": doc.get("nodes", []),
                "wanted": sorted(self.wanted), "last_restore": self.last_restore}

    @staticmethod
    def _log(message, level):
        from opensdv.runtime import log  # imported lazily: runtime starts the default bus channel
        log.add(message, level=level, source="platform")


state = RunState()  # the platform's instance
