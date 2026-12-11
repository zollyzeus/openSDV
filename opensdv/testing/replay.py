"""Log replay: send the frames of an ASC or BLF log back onto a channel at their recorded timing.

ASC lines look like `0.000000 1  123  Rx   d 8 40 1F 82 00 00 00 00 00` (as written by the platform's
own export and by Vector tools).  BLF files are read via python-can's BLFReader.
Speed 2.0 replays twice as fast; 0 replays as fast as possible.
"""
import os
import re
import tempfile
import threading
import time
import uuid

from opensdv.core import can_io

_LINE = re.compile(r"^\s*([\d.]+)\s+\d+\s+([0-9A-Fa-f]+)x?\s+(?:Rx|Tx)\s+d\s+(\d+)\s+((?:[0-9A-Fa-f]{2}\s*)+)")


def parse_asc(text):
    frames = []
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        data = bytes.fromhex(m.group(4).replace(" ", "")[: 2 * int(m.group(3))])
        frames.append((float(m.group(1)), int(m.group(2), 16), data))
    return frames


def parse_blf(data: bytes):
    """Parse a BLF file (binary logging format) and return [(timestamp, can_id, data), ...]."""
    try:
        import can
    except ImportError:
        raise RuntimeError("python-can is required for BLF replay: pip install python-can") from None
    fd, path = tempfile.mkstemp(suffix=".blf")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(data)
        frames = []
        with can.BLFReader(path) as reader:
            for msg in reader:
                frames.append((float(msg.timestamp), int(msg.arbitration_id), bytes(msg.data)))
        return frames
    finally:
        os.unlink(path)


def parse_mf4(data: bytes):
    """Parse an ASAM MDF4 file and return [(timestamp, can_id, frame_data), ...].

    Requires asammdf (pip install asammdf). Reads CAN_DataFrame groups; falls back
    to python-can's MF4Reader when asammdf is not available.
    """
    fd, path = tempfile.mkstemp(suffix=".mf4")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(data)
        return _read_mf4_file(path)
    finally:
        os.unlink(path)


def _read_mf4_file(path: str):
    try:
        import asammdf
        mdf = asammdf.MDF(path)
        frames = []
        for group in mdf.groups:
            channels = {ch.name: ch for ch in group.channels}
            if "CAN_DataFrame.ID" not in channels and "arbitration_id" not in channels:
                continue
            id_name = "CAN_DataFrame.ID" if "CAN_DataFrame.ID" in channels else "arbitration_id"
            data_name = next((n for n in channels if "DataBytes" in n or "data" in n.lower()), None)
            if data_name is None:
                continue
            ids = mdf.get(id_name, group=mdf.groups.index(group)).samples
            payloads = mdf.get(data_name, group=mdf.groups.index(group)).samples
            ts = mdf.get(id_name, group=mdf.groups.index(group)).timestamps
            for t, cid, raw in zip(ts, ids, payloads):
                frames.append((float(t), int(cid), bytes(raw) if hasattr(raw, "__iter__") else bytes([int(raw)])))
        mdf.close()
        return frames
    except ImportError:
        pass
    # Fallback: python-can MF4Reader
    try:
        import can
        frames = []
        with can.MF4Reader(path) as reader:
            for msg in reader:
                frames.append((float(msg.timestamp), int(msg.arbitration_id), bytes(msg.data)))
        return frames
    except (ImportError, AttributeError):
        raise RuntimeError(
            "MF4 replay requires either asammdf (pip install asammdf) "
            "or python-can >= 4.1 with MF4 support"
        ) from None


class ReplayJob:
    def __init__(self, channel, frames, speed=1.0):
        self.id = uuid.uuid4().hex[:8]
        self.channel = channel
        self.frames = frames
        self.speed = speed
        self.sent = 0
        self.state = "running"
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"replay-{self.id}")
        self._thread.start()

    def _run(self):
        sock = can_io.open_socket(self.channel, recv_own=True, timeout=1)
        try:
            t0 = time.monotonic()
            base = self.frames[0][0] if self.frames else 0.0
            for ts, can_id, data in self.frames:
                if self._stop.is_set():
                    break
                if self.speed > 0:
                    due = t0 + (ts - base) / self.speed
                    delay = due - time.monotonic()
                    if delay > 0 and self._stop.wait(delay):
                        break
                sock.send(can_io.encode(can_id, data))
                self.sent += 1
            self.state = "stopped" if self._stop.is_set() else "done"
        finally:
            sock.close()

    def stop(self):
        self._stop.set()

    def describe(self):
        return {"id": self.id, "channel": self.channel, "state": self.state, "sent": self.sent,
                "total": len(self.frames), "speed": self.speed}
