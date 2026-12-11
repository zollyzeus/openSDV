"""Named recording sessions: multiple independent signal recorders with labels.

Each session has its own SignalRecorder. The global recording.py recorder is for
the single active capture window; this store is for named, parallel sessions.
"""
import threading
import time
import uuid

from opensdv.core.recording import SignalRecorder


class RecordingSessionStore:
    def __init__(self):
        self._sessions = {}  # session_id -> {"id", "name", "recorder": SignalRecorder, "created"}
        self._lock = threading.Lock()

    def create(self, name, signal_names=None, tags=None):
        """Create and start a named session. Returns the session descriptor."""
        name = (name or "").strip()
        if not name:
            raise ValueError("name is required")
        session_id = "sess_" + uuid.uuid4().hex[:6]
        recorder = SignalRecorder()
        recorder.start(signal_names)
        recorder.set_label(name)
        entry = {"id": session_id, "name": name, "created": time.time(),
                 "recorder": recorder, "tags": dict(tags or {})}
        with self._lock:
            self._sessions[session_id] = entry
        return self._describe(entry)

    def stop(self, session_id):
        """Stop a session's recorder. Returns False if not found."""
        with self._lock:
            entry = self._sessions.get(session_id)
        if entry is None:
            return False
        entry["recorder"].stop()
        return True

    def get(self, session_id):
        with self._lock:
            return self._sessions.get(session_id)

    def delete(self, session_id):
        with self._lock:
            entry = self._sessions.pop(session_id, None)
        if entry is None:
            return False
        entry["recorder"].stop()
        return True

    def list_all(self):
        with self._lock:
            return [self._describe(e) for e in self._sessions.values()]

    def record_entry(self, session_id, entry):
        """Forward a trace entry to a named session's recorder."""
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess:
            sess["recorder"].record_entry(entry)

    def to_csv(self, session_id):
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess is None:
            return None
        return sess["recorder"].to_csv()

    def to_json(self, session_id):
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess is None:
            return None
        return sess["recorder"].to_json()

    def add_checkpoint(self, session_id, label):
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess is None:
            return False
        sess["recorder"].add_checkpoint(label)
        return True

    def get_checkpoints(self, session_id):
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess is None:
            return None
        return sess["recorder"].get_checkpoints()

    def to_csv_between_checkpoints(self, session_id, from_label=None, to_label=None):
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess is None:
            return None
        return sess["recorder"].to_csv_between_checkpoints(from_label, to_label)

    def set_tags(self, session_id, tags):
        """Merge *tags* dict into the session's metadata. Returns False if not found."""
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess is None:
            return False
        sess.setdefault("tags", {}).update(tags)
        return True

    def stats(self, session_id):
        """Return frame/signal statistics for the session, or None if not found."""
        with self._lock:
            sess = self._sessions.get(session_id)
        if sess is None:
            return None
        rows = sess["recorder"]._rows
        if not rows:
            return {"frame_count": 0, "signal_count": 0, "channels": [], "duration_s": 0.0,
                    "earliest": None, "latest": None}
        times = [r[0] for r in rows]
        channels = sorted({r[3] for r in rows if len(r) > 3})
        signal_names = sorted({r[1] for r in rows})
        return {
            "frame_count": len(rows),
            "signal_count": len(signal_names),
            "channels": channels,
            "duration_s": round(max(times) - min(times), 3),
            "earliest": min(times),
            "latest": max(times),
        }

    def merge(self, session_ids, name):
        """Create a new session containing all rows from the given session IDs, sorted by time."""
        rows = []
        with self._lock:
            for sid in session_ids:
                sess = self._sessions.get(sid)
                if sess:
                    rows.extend(sess["recorder"]._rows)
        rows.sort(key=lambda r: r[0])
        session_id = "sess_" + uuid.uuid4().hex[:6]
        recorder = SignalRecorder()
        recorder._rows = rows
        recorder._state = "idle"
        entry = {"id": session_id, "name": name or "merged", "created": time.time(),
                 "recorder": recorder, "tags": {"merged_from": session_ids}}
        with self._lock:
            self._sessions[session_id] = entry
        return self._describe(entry)

    def _describe(self, entry):
        status = entry["recorder"].status()
        signal_names = sorted({name for _, name, _, _ in entry["recorder"]._rows}) if entry["recorder"]._rows else []
        started = entry["recorder"]._started or entry["created"]
        is_recording = entry["recorder"].state == "recording"
        duration_s = round((time.time() if is_recording else time.time()) - started, 3) if started else 0.0
        return {"id": entry["id"], "name": entry["name"], "created": entry["created"],
                "state": status["state"], "rows": status["rows"],
                "signals": signal_names, "duration_s": duration_s,
                "tags": entry.get("tags", {})}
