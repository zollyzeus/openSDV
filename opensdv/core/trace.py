"""Bounded trace buffer fed by a monitor socket on the bus."""
import threading
import time
from collections import deque

import opensdv.core.can_io as can_io
import opensdv.core.events as events


class Trace:
    def __init__(self, channel, maxlen=10000):
        self.channel = channel
        self.frames = deque(maxlen=maxlen)
        self.seq = 0
        self._lock = threading.Lock()
        self._sock = None
        self._thread = None
        self._running = False
        self.listeners = []  # callables(entry) run before the entry is stored and emitted
        self.recording = True  # when False the monitor keeps running but frames are not stored

    def start(self):
        if self._running:
            return
        self._sock = can_io.open_socket(self.channel, recv_own=True, fd=True)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="trace-monitor")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        if self._sock:
            self._sock.close()
            self._sock = None

    def _loop(self):
        while self._running:
            try:
                raw = self._sock.recv(can_io.RECV_SIZE)
            except TimeoutError:
                continue
            except OSError:
                break
            can_id, data, fd_flags = can_io.decode_full(raw)
            if fd_flags is None:
                self.add(can_id, data, fd=False)
            else:
                self.add(can_id, data, fd=True, brs=bool(fd_flags & can_io.CANFD_BRS),
                         esi=bool(fd_flags & can_io.CANFD_ESI))

    def add(self, can_id, data, fd=False, brs=False, esi=False):
        with self._lock:
            entry = {"seq": self.seq, "time": time.time(), "channel": self.channel,
                     "id": can_id, "id_hex": f"0x{can_id:03X}", "data": data.hex(), "fd": fd,
                     "brs": brs if fd else False, "esi": esi if fd else False}
            self.seq += 1
        for listener in self.listeners:
            listener(entry)
        if self.recording:
            with self._lock:
                self.frames.append(entry)
        events.emit("frame", entry, room=f"channel/{self.channel}")
        return entry

    def tail(self, limit=100):
        with self._lock:
            return list(self.frames)[-limit:]
