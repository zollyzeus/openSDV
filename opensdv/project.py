"""Project files: the whole configuration (vECUs, CAN nodes, DBCs, binaries, test scripts, faults,
and imported ODX databases) in one JSON document that can be saved, shared and re-loaded.

Binaries, DBCs, scripts, and ODX databases are embedded, so a project is self-contained. Running
state (started vECUs, running nodes, captured traces) is not part of a project; see runstate.py.
A project carries the per-item auto_start flag, which is the only running-related setting it stores.
"""
import base64
import json
import re
import time
from pathlib import Path

from opensdv.config import RUNTIME_DIR

FORMAT = "opensdv-project"
VERSION = 1
PROJECTS_DIR = RUNTIME_DIR / "projects"
TEMPLATES_DIR = RUNTIME_DIR / "templates"  # same file format as PROJECTS_DIR, listed separately


class ProjectError(ValueError):
    pass


def export_project(name, *, vecus, registry, dbcs, binaries, scripts, injector, odx_store=None):
    binary_ids = {}
    doc_binaries = []
    for ecu in vecus.ecus.values():
        if ecu.binary_id in binary_ids:
            continue
        rec = binaries.get(ecu.binary_id)
        if rec is None:
            raise ProjectError(f"vECU {ecu.name} refers to a missing binary {ecu.binary_id}")
        binary_ids[ecu.binary_id] = len(doc_binaries)
        doc_binaries.append({"ref": len(doc_binaries), "filename": rec["filename"],
                             "load_address": rec.get("load_address", 0),
                             "data": base64.b64encode(Path(rec["path"]).read_bytes()).decode()})
    doc_dbcs = []
    for rec in dbcs.list():
        text = (dbcs.root / rec["id"] / rec["filename"]).read_text()
        doc_dbcs.append({"filename": rec["filename"], "text": text})
    doc_scripts = [{"name": s["name"], "text": Path(s["path"]).read_text()} for s in scripts.scripts.values()]
    doc_vecus = []
    for ecu in vecus.ecus.values():
        config = dict(ecu.config)
        if isinstance(config.get("display"), dict):  # the framebuffer address is resolved at start, not saved
            config["display"] = {k: v for k, v in config["display"].items() if k != "address"}
        doc_vecus.append({"name": ecu.name, "platform": ecu.platform, "binary": binary_ids[ecu.binary_id],
                          "config": config, "auto_start": ecu.auto_start})
    doc_nodes = []
    for node in registry.nodes.values():
        d = node.to_dict()
        tx = []
        for m in d["tx_messages"]:
            if "message" in m:
                tx.append({"message": m["message"], "period_ms": m["period_ms"], "signals": m.get("signals", {}),
                          "brs": m.get("brs", False)})
            else:
                tx.append({"id": m["id"], "data": m["data"], "period_ms": m["period_ms"], "brs": m.get("brs", False)})
        rx_out = []
        for r in d.get("rx_messages", []):
            item = {"message": r["message"]} if r.get("message") else {"id": r["id"]}
            if r.get("respond"):
                item["respond"] = r["respond"]
            rx_out.append(item)
        entry = {"name": d["name"], "role": d["role"], "tx_messages": tx, "auto_start": d["auto_start"]}
        if rx_out:
            entry["rx_messages"] = rx_out
        doc_nodes.append(entry)
    doc_odx = []
    if odx_store is not None:
        for oid, entry in odx_store.items():
            try:
                raw = entry["raw"]  # bytes stored at import time
            except KeyError:
                continue  # databases imported before this version have no raw bytes; skip
            doc_odx.append({"id": oid, "filename": entry["filename"],
                             "data": base64.b64encode(raw).decode()})
    return {"format": FORMAT, "version": VERSION, "name": name,
            "saved": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "dbcs": doc_dbcs, "binaries": doc_binaries, "vecus": doc_vecus,
            "can_nodes": doc_nodes, "eut": next((n.name for n in registry.nodes.values() if n.id == registry.eut_id), None),
            "scripts": doc_scripts, "faults": injector.export_rules(), "odx_databases": doc_odx}


def validate(doc):
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ProjectError("not an OpenSDV project file")
    if doc.get("version") != VERSION:
        raise ProjectError(f"unsupported project version {doc.get('version')}; this build reads version {VERSION}")
    for key in ("dbcs", "binaries", "vecus", "can_nodes", "scripts", "faults"):
        if not isinstance(doc.get(key, []), list):
            raise ProjectError(f"'{key}' must be a list")
    for v in doc.get("vecus", []):
        if v.get("binary") not in range(len(doc.get("binaries", []))):
            raise ProjectError(f"vECU {v.get('name')} refers to an unknown binary index")
    return doc


def import_project(doc, *, vecus, registry, dbcs, binaries, scripts, injector, odx_store=None, replace=True):
    doc = validate(doc)
    if replace:
        for ecu_id in list(vecus.ecus):
            vecus.delete(ecu_id)
        for node_id in list(registry.nodes):
            registry.delete(node_id)
        for rec in dbcs.list():
            dbcs.delete(rec["id"])
        scripts.clear()
        injector.clear()
        if odx_store is not None:
            odx_store.clear()
    # DBCs first: CAN nodes refer to their messages by name
    for d in doc.get("dbcs", []):
        dbcs.add(d["filename"], d["text"])
    bin_ids = []
    for b in doc.get("binaries", []):
        try:
            rec = binaries.add(b["filename"], base64.b64decode(b["data"]), int(b.get("load_address", 0)))
        except (ValueError, KeyError, RuntimeError) as e:
            raise ProjectError(f"binary {b.get('filename')}: {e}")
        bin_ids.append(rec["id"])
    created = {"vecus": [], "can_nodes": [], "scripts": 0}
    for v in doc.get("vecus", []):
        try:
            ecu = vecus.create(v["name"], v["platform"], bin_ids[v["binary"]], v.get("config") or {},
                               auto_start=bool(v.get("auto_start", False)))
        except (ValueError, KeyError) as e:
            raise ProjectError(f"vECU {v.get('name')}: {e}")
        created["vecus"].append(ecu.id)
    eut_id = None
    for n in doc.get("can_nodes", []):
        try:
            node = registry.create(n["name"], n.get("tx_messages"), n.get("role", "ECU"),
                                   rx_messages=n.get("rx_messages"),
                                   auto_start=bool(n.get("auto_start", False)))
        except (ValueError, KeyError, TypeError) as e:
            raise ProjectError(f"CAN node {n.get('name')}: {e}")
        created["can_nodes"].append(node.id)
        if doc.get("eut") == n["name"]:
            eut_id = node.id
    if eut_id:
        registry.set_eut(eut_id)
    for s in doc.get("scripts", []):
        try:
            scripts.add(s["name"], s["text"])
        except ValueError as e:
            raise ProjectError(f"script {s.get('name')}: {e}")
        created["scripts"] += 1
    if doc.get("faults"):
        try:
            injector.set_rules(doc["faults"])
        except ValueError as e:
            raise ProjectError(f"fault rules: {e}")
    odx_count = 0
    if odx_store is not None:
        from opensdv.core import odx as odx_mod
        for entry in doc.get("odx_databases", []):
            try:
                raw = base64.b64decode(entry["data"])
                filename = entry.get("filename", "layer.odx-d")
                name_lower = filename.lower()
                if name_lower.endswith(".pdx") or raw[:2] == b"PK":
                    db = odx_mod.parse_pdx(raw)
                else:
                    db = odx_mod.parse_odx_d(raw, name=filename)
                oid = entry.get("id") or __import__("uuid").uuid4().hex[:8]
                sm = odx_mod.StateMachine(db)
                odx_store[oid] = {"db": db, "filename": filename,
                                  "state_machine": sm, "raw": raw}
                odx_count += 1
            except Exception as e:
                raise ProjectError(f"ODX database {entry.get('filename')}: {e}")
    return {"name": doc.get("name", ""), "dbcs": len(doc.get("dbcs", [])), "binaries": len(bin_ids),
            "vecus": len(created["vecus"]), "can_nodes": len(created["can_nodes"]),
            "scripts": created["scripts"], "faults": len(doc.get("faults", [])),
            "odx_databases": odx_count}


def safe_name(name):
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")
    if not slug:
        raise ProjectError("project name must contain letters or digits")
    return slug


def save_named(doc):
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = PROJECTS_DIR / f"{safe_name(doc['name'])}.opensdv.json"
    path.write_text(json.dumps(doc, indent=2))
    return path


def list_saved():
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(PROJECTS_DIR.glob("*.opensdv.json")):
        try:
            doc = json.loads(p.read_text())
            out.append({"file": p.name, "name": doc.get("name", p.stem), "saved": doc.get("saved"),
                        "vecus": len(doc.get("vecus", [])), "can_nodes": len(doc.get("can_nodes", []))})
        except (OSError, ValueError):
            continue
    return out


def load_saved(file_name):
    return _load_from(PROJECTS_DIR, file_name, "saved project")


def save_template(doc):
    """A template is a project file filed under TEMPLATES_DIR: it loads through import_project() like any
    other project, and is listed by list_templates() instead of list_saved()."""
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    path = TEMPLATES_DIR / f"{safe_name(doc['name'])}.opensdv.json"
    path.write_text(json.dumps(doc, indent=2))
    return path


def list_templates():
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(TEMPLATES_DIR.glob("*.opensdv.json")):
        try:
            doc = json.loads(p.read_text())
            out.append({"file": p.name, "name": doc.get("name", p.stem), "saved": doc.get("saved"),
                        "vecus": len(doc.get("vecus", [])), "can_nodes": len(doc.get("can_nodes", []))})
        except (OSError, ValueError):
            continue
    return out


def load_template(file_name):
    return _load_from(TEMPLATES_DIR, file_name, "template")


def _load_from(directory, file_name, what):
    if "/" in file_name or not file_name.endswith(".opensdv.json"):
        raise ProjectError("invalid project file name")
    path = directory / file_name
    if not path.exists():
        raise ProjectError(f"no such {what}")
    return json.loads(path.read_text())
