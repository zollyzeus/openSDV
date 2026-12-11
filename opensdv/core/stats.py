"""Per-channel bus statistics: message counts, cycle times, and bus load.

Bus load uses the nominal frame length of a classic CAN data frame, 47 + 8 * DLC bits, without bit
stuffing. The load is therefore a slight underestimate on busy buses with many stuffed bits.
"""
import math
import threading
import time
from collections import deque

FRAME_OVERHEAD_BITS = 47


class ChannelStats:
    def __init__(self, bitrate=500_000, window_s=10.0, cycle_history=200):
        self.bitrate = bitrate
        self.window_s = window_s
        self.cycle_history = cycle_history
        self.messages = {}   # id -> {count, first, last, cycles(deque), dlc}
        self.window = deque()  # (time, bits)
        self.total = 0
        self._lock = threading.Lock()

    def on_frame(self, entry):
        t = entry["time"]
        dlc = len(entry["data"]) // 2
        bits = FRAME_OVERHEAD_BITS + 8 * dlc
        with self._lock:
            self.total += 1
            m = self.messages.get(entry["id"])
            if m is None:
                m = {"count": 0, "first": t, "last": None, "cycles": deque(maxlen=self.cycle_history), "dlc": dlc,
                     "name": entry.get("message")}
                self.messages[entry["id"]] = m
            if m["last"] is not None:
                m["cycles"].append(t - m["last"])
            m["count"] += 1
            m["last"] = t
            m["dlc"] = dlc
            if entry.get("message"):
                m["name"] = entry["message"]
            self.window.append((t, bits))
            cutoff = t - self.window_s
            while self.window and self.window[0][0] < cutoff:
                self.window.popleft()

    def frames_per_second(self, now=None):
        """Frames received in the last `window_s` seconds, per second of observed span."""
        now = now or time.time()
        with self._lock:
            n = sum(1 for t, _ in self.window if t >= now - self.window_s)
            elapsed = min(self.window_s, now - self.window[0][0]) if self.window else 0.0
        return n / elapsed if elapsed > 0 else 0.0

    def snapshot(self, now=None):
        now = now or time.time()
        with self._lock:
            window_bits = sum(b for t, b in self.window if t >= now - self.window_s)
            elapsed = min(self.window_s, now - self.window[0][0]) if self.window else 0.0
            load = (window_bits / (elapsed * self.bitrate) * 100.0) if elapsed > 0 else 0.0
            rows = []
            for fid, m in sorted(self.messages.items()):
                cyc = list(m["cycles"])
                if cyc:
                    avg_c = sum(cyc) / len(cyc)
                    stddev_c = math.sqrt(sum((c - avg_c) ** 2 for c in cyc) / len(cyc))
                    cycle_ms = {
                        "min": round(min(cyc) * 1000, 3),
                        "max": round(max(cyc) * 1000, 3),
                        "avg": round(avg_c * 1000, 3),
                        "stddev": round(stddev_c * 1000, 3),
                    }
                else:
                    cycle_ms = None
                rows.append({
                    "id": fid, "id_hex": f"0x{fid:03X}", "name": m["name"], "dlc": m["dlc"], "count": m["count"],
                    "cycle_ms": cycle_ms,
                })
        return {"total_frames": self.total, "bus_load_percent": round(load, 2), "bitrate": self.bitrate,
                "window_s": self.window_s, "messages": rows}
