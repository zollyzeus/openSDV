"""Loaded DBC databases: stored on disk, reloaded on startup, resolved by message ID or name."""
import json
import uuid
from datetime import datetime
from pathlib import Path

from opensdv.config import RUNTIME_DIR
from opensdv.core.dbc import parse


class DbcStore:
    def __init__(self, root: Path = None):
        self.root = root or (RUNTIME_DIR / "dbc")
        self.root.mkdir(parents=True, exist_ok=True)
        self.databases = {}
        self._filters = {}  # dbc_id -> set of allowed CAN IDs (None = allow all)
        for meta in sorted(self.root.glob("*/meta.json")):
            rec = json.loads(meta.read_text())
            self.databases[rec["id"]] = {"record": rec, "messages": parse((meta.parent / rec["filename"]).read_text())}

    def add(self, filename, text):
        messages = parse(text)
        if not messages:
            raise ValueError("no BO_ messages found; is this a DBC file?")
        dbc_id = uuid.uuid4().hex[:8]
        folder = self.root / dbc_id
        folder.mkdir()
        name = Path(filename).name
        (folder / name).write_text(text)
        rec = {"id": dbc_id, "filename": name, "loaded": datetime.now().isoformat(timespec="seconds"),
               "message_count": len(messages),
               "signal_count": sum(len(m.signals) for m in messages.values())}
        (folder / "meta.json").write_text(json.dumps(rec, indent=2))
        self.databases[dbc_id] = {"record": rec, "messages": messages}
        return rec

    def delete(self, dbc_id):
        db = self.databases.pop(dbc_id, None)
        if db is None:
            return False
        for p in (self.root / dbc_id).glob("*"):
            p.unlink()
        (self.root / dbc_id).rmdir()
        return True

    def list(self):
        return [d["record"] for d in self.databases.values()]

    def message_maps(self):
        """Newest database first; respects per-DBC message ID filters."""
        result = []
        for dbc_id, d in reversed(list(self.databases.items())):
            allowed = self._filters.get(dbc_id)
            if allowed is None:
                result.append(d["messages"])
            else:
                result.append({k: v for k, v in d["messages"].items() if k in allowed})
        return result

    def set_filter(self, dbc_id, message_ids):
        """Restrict decoding to only the given CAN IDs for this DBC.

        message_ids — iterable of ints; empty list or None clears the filter.
        Returns False if the dbc_id is unknown.
        """
        if dbc_id not in self.databases:
            return False
        ids = set(int(i) for i in message_ids) if message_ids else None
        self._filters[dbc_id] = ids
        return True

    def get_filter(self, dbc_id):
        """Return the current filter set (set of ints) or None if no filter is set."""
        return self._filters.get(dbc_id)

    def clear_filter(self, dbc_id):
        """Remove any CAN ID filter for this DBC. Returns False if dbc_id unknown."""
        if dbc_id not in self.databases:
            return False
        self._filters.pop(dbc_id, None)
        return True

    def diff(self, id_a, id_b):
        """Compare two loaded DBCs. Returns {added, removed, changed} signal lists.

        added   — signals in B not in A (by name)
        removed — signals in A not in B
        changed — signals present in both but with different properties
        Returns None if either id is unknown.
        """
        db_a = self.databases.get(id_a)
        db_b = self.databases.get(id_b)
        if db_a is None or db_b is None:
            return None
        sigs_a = {s["name"]: s for s in self._flat_signals(db_a["messages"])}
        sigs_b = {s["name"]: s for s in self._flat_signals(db_b["messages"])}
        keys_a, keys_b = set(sigs_a), set(sigs_b)
        added = [sigs_b[n] for n in sorted(keys_b - keys_a)]
        removed = [sigs_a[n] for n in sorted(keys_a - keys_b)]
        changed = []
        _CMP = ("unit", "factor", "offset", "minimum", "maximum", "start", "length")
        for name in sorted(keys_a & keys_b):
            sa, sb = sigs_a[name], sigs_b[name]
            diffs = {k: {"a": sa[k], "b": sb[k]} for k in _CMP if sa.get(k) != sb.get(k)}
            if diffs:
                changed.append({"name": name, "changes": diffs})
        return {"added": added, "removed": removed, "changed": changed,
                "added_count": len(added), "removed_count": len(removed), "changed_count": len(changed)}

    def _flat_signals(self, messages):
        result = []
        for msg in messages.values():
            for sig in msg.signals.values():
                result.append({"name": sig.name, "message": msg.name, "message_id": msg.id,
                                "unit": sig.unit, "factor": sig.factor, "offset": sig.offset,
                                "minimum": sig.minimum, "maximum": sig.maximum,
                                "start": sig.start, "length": sig.length})
        return result

    def find_message(self, name_or_id):
        for maps in self.message_maps():
            if isinstance(name_or_id, int):
                if name_or_id in maps:
                    return maps[name_or_id]
            else:
                for msg in maps.values():
                    if msg.name == name_or_id:
                        return msg
        return None

    def messages(self, dbc_id):
        db = self.databases.get(dbc_id)
        return None if db is None else [m.to_dict() for m in db["messages"].values()]

    def list_signals(self, dbc_id):
        """Return a flat list of all signals in a DBC with their message context.

        Each entry: {name, message, message_id, unit, minimum, maximum, factor, offset,
                     start, length, big_endian, signed}
        Returns None if the dbc_id is not loaded.
        """
        db = self.databases.get(dbc_id)
        if db is None:
            return None
        result = []
        for msg in db["messages"].values():
            for sig in msg.signals.values():
                result.append({
                    "name": sig.name,
                    "message": msg.name,
                    "message_id": msg.id,
                    "unit": sig.unit,
                    "minimum": sig.minimum,
                    "maximum": sig.maximum,
                    "factor": sig.factor,
                    "offset": sig.offset,
                    "start": sig.start,
                    "length": sig.length,
                    "big_endian": sig.big_endian,
                    "signed": sig.signed,
                })
        return result

    def patch_message(self, dbc_id, msg_id, name=None, dlc=None, sender=None):
        """Update mutable fields of an existing message. Returns the updated dict or None if not found."""
        db = self.databases.get(dbc_id)
        if db is None:
            return None
        msg = db["messages"].get(msg_id)
        if msg is None:
            return None
        if name is not None:
            msg.name = name
        if dlc is not None:
            msg.dlc = int(dlc)
        if sender is not None:
            msg.sender = sender
        db["record"]["message_count"] = len(db["messages"])
        db["record"]["signal_count"] = sum(len(m.signals) for m in db["messages"].values())
        return msg.to_dict()

    def add_message(self, dbc_id, msg_id, name, dlc, sender="Vector__XXX"):
        """Add a new empty message. Returns the dict or None if the dbc_id is unknown."""
        from opensdv.core.dbc import Message
        db = self.databases.get(dbc_id)
        if db is None:
            return None
        msg = Message(id=int(msg_id), name=name, dlc=int(dlc), sender=sender)
        db["messages"][msg.id] = msg
        db["record"]["message_count"] = len(db["messages"])
        db["record"]["signal_count"] = sum(len(m.signals) for m in db["messages"].values())
        return msg.to_dict()

    def remove_message(self, dbc_id, msg_id):
        db = self.databases.get(dbc_id)
        if db is None:
            return False
        removed = db["messages"].pop(int(msg_id), None)
        if removed is None:
            return False
        db["record"]["message_count"] = len(db["messages"])
        db["record"]["signal_count"] = sum(len(m.signals) for m in db["messages"].values())
        return True

    def patch_signal(self, dbc_id, msg_id, sig_name, **kwargs):
        """Create or update a signal on a message. kwargs: start, length, big_endian, signed, factor,
        offset, minimum, maximum, unit. Returns updated signal dict or None if dbc/message not found."""
        from opensdv.core.dbc import Signal
        db = self.databases.get(dbc_id)
        if db is None:
            return None
        msg = db["messages"].get(int(msg_id))
        if msg is None:
            return None
        sig = msg.signals.get(sig_name)
        if sig is None:
            sig = Signal(name=sig_name, start=kwargs.get("start", 0),
                         length=kwargs.get("length", 8), big_endian=bool(kwargs.get("big_endian", False)),
                         signed=bool(kwargs.get("signed", False)),
                         factor=float(kwargs.get("factor", 1.0)), offset=float(kwargs.get("offset", 0.0)),
                         minimum=float(kwargs.get("minimum", 0.0)), maximum=float(kwargs.get("maximum", 0.0)),
                         unit=str(kwargs.get("unit", "")))
            msg.signals[sig_name] = sig
        else:
            for k, v in kwargs.items():
                if k in ("start", "length"):
                    setattr(sig, k, int(v))
                elif k in ("big_endian", "signed"):
                    setattr(sig, k, bool(v))
                elif k in ("factor", "offset", "minimum", "maximum"):
                    setattr(sig, k, float(v))
                elif k == "unit":
                    sig.unit = str(v)
        db["record"]["signal_count"] = sum(len(m.signals) for m in db["messages"].values())
        return {"name": sig.name, "start": sig.start, "length": sig.length,
                "endian": "big" if sig.big_endian else "little", "signed": sig.signed,
                "factor": sig.factor, "offset": sig.offset, "unit": sig.unit,
                "min": sig.minimum, "max": sig.maximum}

    def remove_signal(self, dbc_id, msg_id, sig_name):
        db = self.databases.get(dbc_id)
        if db is None:
            return False
        msg = db["messages"].get(int(msg_id))
        if msg is None:
            return False
        if sig_name not in msg.signals:
            return False
        del msg.signals[sig_name]
        db["record"]["signal_count"] = sum(len(m.signals) for m in db["messages"].values())
        return True

    def reload(self, dbc_id):
        """Re-read the DBC file from disk and swap the in-memory message dict.

        Returns the updated record dict, or None if the dbc_id is unknown.
        Raises ValueError if the file is missing or contains no messages.
        """
        db = self.databases.get(dbc_id)
        if db is None:
            return None
        folder = self.root / dbc_id
        filename = db["record"]["filename"]
        filepath = folder / filename
        if not filepath.exists():
            raise ValueError(f"DBC file not found on disk: {filepath}")
        text = filepath.read_text()
        messages = parse(text)
        if not messages:
            raise ValueError("reloaded file contains no BO_ messages")
        rec = db["record"].copy()
        rec["message_count"] = len(messages)
        rec["signal_count"] = sum(len(m.signals) for m in messages.values())
        rec["reloaded"] = datetime.now().isoformat(timespec="seconds")
        (folder / "meta.json").write_text(json.dumps(rec, indent=2))
        self.databases[dbc_id] = {"record": rec, "messages": messages}
        return rec

    def export_dbc(self, dbc_id):
        """Serialise the current in-memory message dict back to DBC text. Returns None if unknown."""
        db = self.databases.get(dbc_id)
        if db is None:
            return None
        lines = ['VERSION ""', '', 'NS_ :', '', 'BS_:', '', 'BU_:', '']
        for msg in db["messages"].values():
            lines.append(f'BO_ {msg.id} {msg.name}: {msg.dlc} {msg.sender}')
            for sig in msg.signals.values():
                byte_order = "0" if sig.big_endian else "1"
                sign = "-" if sig.signed else "+"
                lines.append(
                    f' SG_ {sig.name} : {sig.start}|{sig.length}@{byte_order}{sign}'
                    f' ({sig.factor},{sig.offset}) [{sig.minimum}|{sig.maximum}]'
                    f' "{sig.unit}" {",".join(sig.receivers) if sig.receivers else "Vector__XXX"}'
                )
            lines.append('')
        return '\n'.join(lines)
