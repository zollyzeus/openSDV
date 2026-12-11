"""reqforge: requirements management for openSDV (see opensdv/prompt.md).

A Requirement covers the categories prompt.md names: functional, network-db (network/signal
database requirements), performance, hmi, regulatory, certification. Each requirement carries a
verification method (test/inspect/analyze/demonstrate, the standard V&V set), a status, and a set
of typed links — to a derived-from parent requirement, an owning ECU, an implementation file, a
test file/function, or a commit — so traceability is data on the requirement, not a separately
maintained spreadsheet.

Persistence: one JSON file (RUNTIME_DIR/reqforge/requirements.json) holds every requirement, each
with its own append-only `history` of prior versions, so nothing is lost on edit. `create_baseline`
snapshots the whole store under a name (RUNTIME_DIR/reqforge/baselines/<name>.json); `diff_baseline`
compares the live store against one. CSV import/export round-trips with coverage.py's existing CSV
convention (an "id" column). ReqIF import/export is a deliberately minimal subset of the ReqIF
standard (flat SPEC-OBJECTS, no SPECIFICATION hierarchy or tool extensions) — enough to round-trip
this store's own export, not a general-purpose ReqIF reader.
"""
import csv
import io
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from opensdv.config import RUNTIME_DIR

TYPES = ("functional", "network-db", "performance", "hmi", "regulatory", "certification")
STATUSES = ("draft", "approved", "implemented", "verified", "deferred", "rejected")
VERIFICATION_METHODS = ("test", "inspect", "analyze", "demonstrate")
LINK_TYPES = ("derived_from", "ecu", "impl_file", "test_file", "test_function", "commit")

_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _validate_links(links):
    out = []
    for link in links or []:
        ltype = link.get("type")
        ref = link.get("ref")
        if ltype not in LINK_TYPES:
            raise ValueError(f"unknown link type {ltype!r}; must be one of {LINK_TYPES}")
        if not ref:
            raise ValueError(f"link of type {ltype!r} needs a ref")
        out.append({"type": ltype, "ref": str(ref)})
    return out


def _validate_fields(type_, verification_method, status):
    if type_ not in TYPES:
        raise ValueError(f"type must be one of {TYPES}, got {type_!r}")
    if verification_method not in VERIFICATION_METHODS:
        raise ValueError(f"verification_method must be one of {VERIFICATION_METHODS}, got {verification_method!r}")
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, got {status!r}")


class RequirementStore:
    def __init__(self, root: Path = None):
        self.root = root or (RUNTIME_DIR / "reqforge")
        self.root.mkdir(parents=True, exist_ok=True)
        self._path = self.root / "requirements.json"
        self._baselines_dir = self.root / "baselines"
        self._baselines_dir.mkdir(parents=True, exist_ok=True)
        self._requirements = {}
        self._seq = 0
        if self._path.exists():
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self._requirements = data.get("requirements", {})
            self._seq = data.get("next_seq", 0)

    def _save(self):
        self._path.write_text(
            json.dumps({"requirements": self._requirements, "next_seq": self._seq}, indent=2),
            encoding="utf-8",
        )

    def add(self, text, type, verification_method, id=None, rationale="", priority="P3",
            status="draft", links=None):
        _validate_fields(type, verification_method, status)
        links = _validate_links(links)
        if not text or not text.strip():
            raise ValueError("text is required")
        if id is None:
            self._seq += 1
            id = f"REQ-{self._seq:05d}"
        elif id in self._requirements:
            raise ValueError(f"requirement {id!r} already exists")
        elif not _ID_RE.match(id):
            raise ValueError(f"invalid id {id!r}: must start with a letter and contain only letters, digits, . _ -")
        record = {
            "id": id, "type": type, "text": text, "rationale": rationale,
            "verification_method": verification_method, "priority": priority, "status": status,
            "links": links, "version": 1, "created_at": _now(), "updated_at": _now(), "history": [],
        }
        self._requirements[id] = record
        self._save()
        return dict(record)

    def get(self, id):
        r = self._requirements.get(id)
        return dict(r) if r else None

    def list(self, type=None, status=None, ecu=None, q=None):
        out = []
        for r in self._requirements.values():
            if type is not None and r["type"] != type:
                continue
            if status is not None and r["status"] != status:
                continue
            if ecu is not None and not any(l["type"] == "ecu" and l["ref"] == ecu for l in r["links"]):
                continue
            if q is not None and q.lower() not in r["text"].lower() and q.lower() not in r["id"].lower():
                continue
            out.append(dict(r))
        return sorted(out, key=lambda r: r["id"])

    def update(self, id, **patch):
        r = self._requirements.get(id)
        if r is None:
            return None
        allowed = {"text", "type", "rationale", "verification_method", "priority", "status", "links"}
        unknown = set(patch) - allowed
        if unknown:
            raise ValueError(f"cannot patch field(s): {sorted(unknown)}")
        new_type = patch.get("type", r["type"])
        new_vm = patch.get("verification_method", r["verification_method"])
        new_status = patch.get("status", r["status"])
        _validate_fields(new_type, new_vm, new_status)
        snapshot = {k: v for k, v in r.items() if k != "history"}
        r["history"].append(snapshot)
        if "links" in patch:
            patch["links"] = _validate_links(patch["links"])
        r.update(patch)
        r["version"] += 1
        r["updated_at"] = _now()
        self._save()
        return dict(r)

    def delete(self, id):
        if id not in self._requirements:
            return False
        del self._requirements[id]
        self._save()
        return True

    def add_link(self, id, link_type, ref):
        r = self._requirements.get(id)
        if r is None:
            return None
        link = _validate_links([{"type": link_type, "ref": ref}])[0]
        if link not in r["links"]:
            r["links"].append(link)
            r["updated_at"] = _now()
            self._save()
        return dict(r)

    def remove_link(self, id, link_type, ref):
        r = self._requirements.get(id)
        if r is None:
            return None
        r["links"] = [l for l in r["links"] if not (l["type"] == link_type and l["ref"] == ref)]
        r["updated_at"] = _now()
        self._save()
        return dict(r)

    # ── Baselines ────────────────────────────────────────────────────────

    def create_baseline(self, name):
        path = self._baselines_dir / f"{name}.json"
        if path.exists():
            raise ValueError(f"baseline {name!r} already exists")
        snapshot = {"name": name, "created_at": _now(),
                    "requirements": {k: dict(v) for k, v in self._requirements.items()}}
        path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        return {"name": name, "created_at": snapshot["created_at"], "count": len(self._requirements)}

    def list_baselines(self):
        out = []
        for p in sorted(self._baselines_dir.glob("*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append({"name": data["name"], "created_at": data["created_at"], "count": len(data["requirements"])})
        return out

    def get_baseline(self, name):
        path = self._baselines_dir / f"{name}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def diff_baseline(self, name):
        baseline = self.get_baseline(name)
        if baseline is None:
            return None
        base_reqs = baseline["requirements"]
        base_ids, live_ids = set(base_reqs), set(self._requirements)
        added = sorted(live_ids - base_ids)
        removed = sorted(base_ids - live_ids)
        changed = []
        _CMP = ("text", "type", "status", "priority", "verification_method", "rationale", "links")
        for id in sorted(base_ids & live_ids):
            b, l = base_reqs[id], self._requirements[id]
            diffs = {k: {"before": b.get(k), "after": l.get(k)} for k in _CMP if b.get(k) != l.get(k)}
            if diffs:
                changed.append({"id": id, "changes": diffs})
        return {"baseline": name, "added": added, "removed": removed, "changed": changed,
                "added_count": len(added), "removed_count": len(removed), "changed_count": len(changed)}

    # ── CSV import / export ─────────────────────────────────────────────

    def export_csv(self):
        buf = io.StringIO()
        fields = ["id", "type", "text", "rationale", "verification_method", "priority", "status", "links"]
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        for r in self.list():
            row = {k: r[k] for k in fields if k != "links"}
            row["links"] = ";".join(f"{l['type']}:{l['ref']}" for l in r["links"])
            writer.writerow(row)
        return buf.getvalue()

    def import_csv(self, text, upsert=True):
        reader = csv.DictReader(io.StringIO(text))
        added, updated = [], []
        for row in reader:
            links = []
            if row.get("links"):
                for part in row["links"].split(";"):
                    part = part.strip()
                    if not part or ":" not in part:
                        continue
                    ltype, ref = part.split(":", 1)
                    links.append({"type": ltype, "ref": ref})
            id = row.get("id") or None
            fields = dict(
                text=row.get("text", ""), type=row.get("type", "functional"),
                verification_method=row.get("verification_method", "test"),
                rationale=row.get("rationale", ""), priority=row.get("priority", "P3"),
                status=row.get("status", "draft"), links=links,
            )
            if id and id in self._requirements and upsert:
                self.update(id, **fields)
                updated.append(id)
            else:
                rec = self.add(id=id, **fields)
                added.append(rec["id"])
        return {"added": added, "updated": updated}

    # ── ReqIF import / export (minimal subset) ──────────────────────────

    def export_reqif(self):
        root = ET.Element("REQ-IF", xmlns="http://www.omg.org/spec/ReqIF/20110401/reqif.xml")
        content = ET.SubElement(root, "CORE-CONTENT")
        spec = ET.SubElement(content, "REQ-IF-CONTENT")
        objects = ET.SubElement(spec, "SPEC-OBJECTS")
        for r in self.list():
            obj = ET.SubElement(objects, "SPEC-OBJECT", attrib={"IDENTIFIER": r["id"]})
            values = ET.SubElement(obj, "VALUES")
            for attr_name, attr_val in (
                ("ReqIF.Text", r["text"]), ("ReqIF.Type", r["type"]), ("ReqIF.Status", r["status"]),
                ("ReqIF.Priority", r["priority"]), ("ReqIF.VerificationMethod", r["verification_method"]),
                ("ReqIF.Rationale", r["rationale"]),
            ):
                av = ET.SubElement(values, "ATTRIBUTE-VALUE-STRING", attrib={"THE-VALUE": attr_val or ""})
                ET.SubElement(av, "DEFINITION").text = attr_name
        return ET.tostring(root, encoding="unicode")

    def import_reqif(self, text):
        root = ET.fromstring(text)
        ns = {"r": "http://www.omg.org/spec/ReqIF/20110401/reqif.xml"}
        added, updated = [], []
        for obj in root.findall(".//r:SPEC-OBJECT", ns) or root.findall(".//SPEC-OBJECT"):
            id = obj.get("IDENTIFIER")
            attrs = {}
            for av in obj.findall(".//*[@THE-VALUE]"):
                defn = av.find("r:DEFINITION", ns)
                if defn is None:
                    defn = av.find("DEFINITION")
                name = defn.text if defn is not None else None
                if name:
                    attrs[name] = av.get("THE-VALUE", "")
            fields = dict(
                text=attrs.get("ReqIF.Text", ""), type=attrs.get("ReqIF.Type", "functional"),
                verification_method=attrs.get("ReqIF.VerificationMethod", "test"),
                rationale=attrs.get("ReqIF.Rationale", ""), priority=attrs.get("ReqIF.Priority", "P3"),
                status=attrs.get("ReqIF.Status", "draft"), links=[],
            )
            if id in self._requirements:
                self.update(id, **fields)
                updated.append(id)
            else:
                rec = self.add(id=id, **fields)
                added.append(rec["id"])
        return {"added": added, "updated": updated}

    # ── RTM generation ───────────────────────────────────────────────────

    def generate_rtm_rows(self):
        """One row per requirement, in the RTM.xlsx 10-column shape (see planning/RTM.xlsx):
        Phase, Item ID, Requirement, Priority, Status, Impl File(s), Test File, Test Function,
        Commit, Notes. Unlike the hand-run batch-script rows this is generated straight from the
        live reqforge store, so it is always in sync with what reqforge actually holds."""
        rows = []
        for r in self.list():
            impl_files = [l["ref"] for l in r["links"] if l["type"] == "impl_file"]
            test_files = [l["ref"] for l in r["links"] if l["type"] == "test_file"]
            test_funcs = [l["ref"] for l in r["links"] if l["type"] == "test_function"]
            commits = [l["ref"] for l in r["links"] if l["type"] == "commit"]
            ecus = [l["ref"] for l in r["links"] if l["type"] == "ecu"]
            notes = r["rationale"]
            if ecus:
                notes = (notes + " " if notes else "") + f"[ECU: {', '.join(ecus)}]"
            rows.append({
                "Phase": r["type"], "Item ID": r["id"], "Requirement": r["text"],
                "Priority": r["priority"], "Status": r["status"].capitalize(),
                "Impl File(s)": ", ".join(impl_files), "Test File": ", ".join(test_files),
                "Test Function": ", ".join(test_funcs), "Commit": ", ".join(commits), "Notes": notes,
            })
        return rows


_store = None


def get_store():
    global _store
    if _store is None:
        _store = RequirementStore()
    return _store
