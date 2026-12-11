"""CANoe.ADAS scene replay — read back MF4 recordings with generic signal channels.

Extends the basic CAN frame replay in core/replay.py to handle ADAS-style MF4 recordings
that contain both CAN bus data and additional sensor signal channels (GPS, radar tracks,
camera exposure, object lists, environmental channels).

API:
    AdasReplay(path_or_bytes)         — parse an MF4 file
    replay.can_frames                 — list of (timestamp, can_id, bytes) for CAN replay
    replay.signal_channels            — list of SignalChannel(name, timestamps, samples)
    replay.replay_signals(sysvar_fn)  — iterate (ts, name, value) in time order
"""
import os
import tempfile
import threading
import time


class SignalChannel:
    """One generic (non-CAN) signal channel from an MF4 recording."""

    def __init__(self, name, timestamps, samples):
        self.name = name
        self.timestamps = list(timestamps)
        self.samples = list(samples)

    def __len__(self):
        return len(self.timestamps)


class AdasReplay:
    """Parse an MF4 file and separate CAN frame data from generic sensor signal channels.

    CAN channels (CAN_DataFrame.*) feed into the existing replay infrastructure.
    All other channels are exposed as SignalChannel objects for sysvar injection.
    """

    CAN_PREFIX = "CAN_DataFrame."

    def __init__(self, path_or_bytes):
        try:
            from asammdf import MDF
        except ImportError:
            raise RuntimeError("asammdf is required for ADAS MF4 replay")

        _tmp = None
        if isinstance(path_or_bytes, (bytes, bytearray)):
            fd, _tmp = tempfile.mkstemp(suffix=".mf4")
            os.close(fd)
            with open(_tmp, "wb") as f:
                f.write(path_or_bytes)
            path = _tmp
        else:
            path = str(path_or_bytes)

        try:
            mdf = MDF(path)
            self.can_frames = self._read_can_frames(mdf)
            self.signal_channels = self._read_signal_channels(mdf)
        finally:
            if _tmp and os.path.exists(_tmp):
                os.unlink(_tmp)

    def _read_can_frames(self, mdf):
        frames = []
        try:
            ids_sig = mdf.get("CAN_DataFrame.ID")
            dlc_sig = mdf.get("CAN_DataFrame.DLC")
            data_sig = mdf.get("CAN_DataFrame.DataBytes")
        except Exception:
            return frames
        for i, ts in enumerate(ids_sig.timestamps):
            can_id = int(ids_sig.samples[i])
            dlc = int(dlc_sig.samples[i])
            raw = bytes(data_sig.samples[i][:dlc])
            frames.append((float(ts), can_id, raw))
        return frames

    def _read_signal_channels(self, mdf):
        channels = []
        for name in mdf.channels_db:
            # Exclude CAN bus-logging channels (plain or bus-source-qualified, e.g. "CAN.CAN_DataFrame.ID")
            if self.CAN_PREFIX in name:
                continue
            if name in ("time", "timestamps"):
                continue
            try:
                sig = mdf.get(name)
                if len(sig.timestamps) == 0:
                    continue
                channels.append(SignalChannel(name, sig.timestamps.tolist(), sig.samples.tolist()))
            except Exception:
                continue
        return channels

    def replay_signals(self):
        """Yield (timestamp, channel_name, value) for all signal channels in time order."""
        events = []
        for ch in self.signal_channels:
            for ts, val in zip(ch.timestamps, ch.samples):
                events.append((ts, ch.name, val))
        events.sort(key=lambda e: e[0])
        return iter(events)

    def summary(self):
        return {
            "can_frames": len(self.can_frames),
            "signal_channels": len(self.signal_channels),
            "channels": [{"name": ch.name, "samples": len(ch)} for ch in self.signal_channels],
            "duration_s": round((self.can_frames[-1][0] - self.can_frames[0][0])
                                if len(self.can_frames) > 1 else 0.0, 3),
        }


class AdasReplaySession:
    """Replay an AdasReplay: CAN frames into trace, signal channels into sysvars."""

    def __init__(self, session_id, adas, trace, sysvar_fn=None, speed=1.0, filename=""):
        self.id = session_id
        self.filename = filename
        self.speed = max(float(speed), 0.0)
        self.total_can_frames = len(adas.can_frames)
        self.can_frames_sent = 0
        self.signal_events_sent = 0
        self.status = "pending"
        self._adas = adas
        self._trace = trace
        self._sysvar_fn = sysvar_fn   # callable(name, value) — set sysvar
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"adas-replay-{session_id[:8]}")

    def start(self):
        self.status = "running"
        self._thread.start()

    def cancel(self):
        self._stop.set()

    def _run(self):
        try:
            # Merge CAN frames and signal events into one time-ordered stream
            events = [(ts, "can", (can_id, data)) for ts, can_id, data in self._adas.can_frames]
            if self._sysvar_fn:
                for ts, name, val in self._adas.replay_signals():
                    events.append((ts, "sig", (name, val)))
            events.sort(key=lambda e: e[0])

            if not events:
                self.status = "done"
                return

            t0_wall = time.monotonic()
            t0_file = events[0][0]

            for ts, kind, payload in events:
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
                if kind == "can":
                    self._trace.add(payload[0], payload[1])
                    self.can_frames_sent += 1
                elif kind == "sig" and self._sysvar_fn:
                    try:
                        self._sysvar_fn(payload[0], payload[1])
                    except Exception:
                        pass
                    self.signal_events_sent += 1
            self.status = "done"
        except Exception as exc:
            self.status = "error"
            self._error = str(exc)

    def describe(self):
        return {
            "id": self.id,
            "filename": self.filename,
            "status": self.status,
            "can_frames_sent": self.can_frames_sent,
            "total_can_frames": self.total_can_frames,
            "signal_events_sent": self.signal_events_sent,
            "speed": self.speed,
        }
