"""Trace file replay: inject ASC / BLF / MF4 frames into a Trace via its listener chain.

Unlike the socket-based replay in testing/replay.py, frames go through Trace.add() so all
registered listeners (DBC decode, signal statistics, J1939 decode) run on replayed data.
"""
import os
import re
import tempfile
import threading
import time
import uuid

_ASC_LINE = re.compile(
    r"^\s*([\d.]+)\s+\d+\s+([0-9A-Fa-f]+)x?\s+(?:Rx|Tx)\s+(?:d|CANFD)\s+(\d+)\s+((?:[0-9A-Fa-f]{2}\s*)+)"
)


def _read_asc(data: bytes):
    frames = []
    for line in data.decode("utf-8", errors="replace").splitlines():
        m = _ASC_LINE.match(line)
        if not m:
            continue
        dlc = int(m.group(3))
        raw = bytes.fromhex(m.group(4).replace(" ", ""))[:dlc]
        frames.append((float(m.group(1)), int(m.group(2), 16), raw))
    return frames


def _read_blf(data: bytes):
    try:
        import can
    except ImportError:
        raise RuntimeError("python-can is required for BLF replay")
    fd, path = tempfile.mkstemp(suffix=".blf")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(data)
        frames = []
        with can.BLFReader(path) as reader:
            for msg in reader:
                frames.append((msg.timestamp, msg.arbitration_id, bytes(msg.data)))
        return frames
    finally:
        os.unlink(path)


def _read_mf4(data: bytes):
    try:
        from asammdf import MDF
    except ImportError:
        raise RuntimeError("asammdf is required for MF4 replay")
    fd, path = tempfile.mkstemp(suffix=".mf4")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(data)
        mdf = MDF(path)
        ids_sig = mdf.get("CAN_DataFrame.ID")
        dlc_sig = mdf.get("CAN_DataFrame.DLC")
        data_sig = mdf.get("CAN_DataFrame.DataBytes")
        frames = []
        for i, ts in enumerate(ids_sig.timestamps):
            can_id = int(ids_sig.samples[i])
            dlc = int(dlc_sig.samples[i])
            raw = bytes(data_sig.samples[i][:dlc])
            frames.append((float(ts), can_id, raw))
        return frames
    finally:
        os.unlink(path)


_READERS = {".asc": _read_asc, ".blf": _read_blf, ".mf4": _read_mf4, ".mf": _read_mf4}


class ReplaySession:
    """Replays (ts, can_id, data) frames into a Trace via trace.add() at recorded timing."""

    def __init__(self, session_id, frames, trace, speed=1.0, filename=""):
        self.id = session_id
        self.filename = filename
        self.speed = max(float(speed), 0.0)
        self.total_frames = len(frames)
        self.frames_sent = 0
        self.status = "pending"
        self._frames = frames
        self._trace = trace
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"replay-{session_id[:8]}"
        )

    def start(self):
        self.status = "running"
        self._thread.start()

    def cancel(self):
        self._stop.set()

    def _run(self):
        try:
            frames = self._frames
            if not frames:
                self.status = "done"
                return
            t0_wall = time.monotonic()
            t0_file = frames[0][0]
            for ts, can_id, data in frames:
                if self._stop.is_set():
                    self.status = "cancelled"
                    return
                if self.speed > 0:
                    target = t0_wall + (ts - t0_file) / self.speed
                    delay = target - time.monotonic()
                    if delay > 0:
                        self._stop.wait(delay)
                        if self._stop.is_set():
                            self.status = "cancelled"
                            return
                self._trace.add(can_id, data)
                self.frames_sent += 1
            self.status = "done"
        except Exception as exc:
            self.status = "error"
            self._error = str(exc)

    def describe(self):
        return {
            "id": self.id,
            "filename": self.filename,
            "status": self.status,
            "frames_sent": self.frames_sent,
            "total_frames": self.total_frames,
            "speed": self.speed,
        }


class ReplayRegistry:
    def __init__(self):
        self._sessions = {}

    def create(self, file_data: bytes, filename: str, trace, speed=1.0):
        from pathlib import Path
        ext = Path(filename).suffix.lower()
        reader = _READERS.get(ext)
        if reader is None:
            raise ValueError(f"unsupported format {ext!r}; supported: .asc .blf .mf4")
        frames = reader(file_data)
        session = ReplaySession(uuid.uuid4().hex, frames, trace, speed=speed, filename=filename)
        self._sessions[session.id] = session
        session.start()
        return session

    def get(self, session_id):
        return self._sessions.get(session_id)

    def delete(self, session_id):
        session = self._sessions.pop(session_id, None)
        if session:
            session.cancel()
        return session is not None

    def list_all(self):
        return [s.describe() for s in self._sessions.values()]
