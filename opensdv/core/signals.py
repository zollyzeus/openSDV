"""Decoded signal state: latest value per signal plus bounded history and running statistics."""
import threading
import time
from collections import deque


class SignalStore:
    def __init__(self, history=2000, stale_after=1.0):
        self.latest = {}
        self.history = {}
        self._stats = {}   # name -> {"min", "max", "sum", "count"}
        self._forced = {}  # name -> forced_value; substituted in snapshots
        self._maxlen = history
        self.stale_after = stale_after  # a value older than this is treated as absent
        self._lock = threading.Lock()

    def on_frame(self, entry, databases):
        """Trace listener: decode the frame with the first loaded database that knows its ID."""
        for db in databases:
            msg = db.get(entry["id"])
            if msg is None:
                continue
            values = _decode(msg, bytes.fromhex(entry["data"]))
            entry["message"] = msg.name
            entry["signals"] = values
            with self._lock:
                for name, val in values.items():
                    unit = msg.signals[name].unit
                    self.latest[name] = {"value": val, "unit": unit, "message": msg.name, "time": entry["time"]}
                    self.history.setdefault(name, deque(maxlen=self._maxlen)).append((entry["time"], val))
                    st = self._stats.get(name)
                    if st is None:
                        self._stats[name] = {"min": val, "max": val, "sum": val, "count": 1}
                    else:
                        if val < st["min"]:
                            st["min"] = val
                        if val > st["max"]:
                            st["max"] = val
                        st["sum"] += val
                        st["count"] += 1
            return

    def force(self, name, value):
        """Override the snapshot value for a signal. Does not affect history or stats."""
        with self._lock:
            self._forced[name] = value

    def release(self, name):
        """Remove a forced override. Returns True if one was present."""
        with self._lock:
            return self._forced.pop(name, _MISSING) is not _MISSING

    def forced_values(self):
        with self._lock:
            return dict(self._forced)

    def _apply_force(self, entry, name):
        """Return entry with forced value substituted if applicable (caller holds lock)."""
        if name in self._forced:
            entry = dict(entry)
            entry["value"] = self._forced[name]
            entry["forced"] = True
        return entry

    def snapshot(self):
        now = time.time()
        with self._lock:
            result = {}
            for k, v in self.latest.items():
                if k in self._forced or now - v["time"] <= self.stale_after:
                    result[k] = self._apply_force(v, k)
            return result

    def snapshot_with_stats(self):
        """Like snapshot() but each entry also carries min, max, mean, count for the session."""
        now = time.time()
        with self._lock:
            result = {}
            for k, v in self.latest.items():
                if k not in self._forced and now - v["time"] > self.stale_after:
                    continue
                entry = self._apply_force(dict(v), k)
                st = self._stats.get(k)
                if st and st["count"] > 0:
                    entry["min"] = st["min"]
                    entry["max"] = st["max"]
                    entry["mean"] = st["sum"] / st["count"]
                    entry["count"] = st["count"]
                result[k] = entry
            return result

    def clear(self):
        with self._lock:
            self.latest.clear()
            self.history.clear()
            self._stats.clear()
            self._forced.clear()

    def reset_stats(self, name=None):
        """Reset session min/max/sum/count stats.

        If name is given, reset only that signal.
        If name is None, reset all signals.
        History and latest values are preserved.
        Returns the number of signals whose stats were cleared.
        """
        with self._lock:
            if name is not None:
                if name in self._stats:
                    del self._stats[name]
                    return 1
                return 0
            count = len(self._stats)
            self._stats.clear()
            return count

    def signal_stats(self, name):
        """Return session {min, max, mean, count} for one signal, or None if no data."""
        with self._lock:
            st = self._stats.get(name)
            if st is None or st["count"] == 0:
                return None
            return {"min": st["min"], "max": st["max"],
                    "mean": round(st["sum"] / st["count"], 6), "count": st["count"]}

    def partial_snapshot(self, names):
        """Return snapshot entries for the given signal names only, with forced values applied."""
        now = time.time()
        with self._lock:
            result = {}
            for k in names:
                v = self.latest.get(k)
                if v is None:
                    continue
                if k in self._forced or now - v["time"] <= self.stale_after:
                    result[k] = self._apply_force(v, k)
            return result

    def window_stats(self, name, seconds):
        """Return {min, max, mean, stddev, count} for samples within the last `seconds`.
        Returns None if the signal is unknown or has no samples in the window."""
        cutoff = time.time() - seconds
        with self._lock:
            hist = self.history.get(name)
            if hist is None:
                return None
            vals = [v for ts, v in hist if ts >= cutoff]
        if not vals:
            return None
        n = len(vals)
        mn = min(vals)
        mx = max(vals)
        mean = sum(vals) / n
        variance = sum((v - mean) ** 2 for v in vals) / n
        return {"min": mn, "max": mx, "mean": round(mean, 6),
                "stddev": round(variance ** 0.5, 6), "count": n,
                "window_s": seconds}

    def window_stats_batch(self, names, seconds):
        """Return {name: window_stats} for each name; omits names with no data."""
        cutoff = time.time() - seconds
        result = {}
        with self._lock:
            for name in names:
                hist = self.history.get(name)
                if hist is None:
                    continue
                vals = [v for ts, v in hist if ts >= cutoff]
                if not vals:
                    continue
                n = len(vals)
                mean = sum(vals) / n
                variance = sum((v - mean) ** 2 for v in vals) / n
                result[name] = {"min": min(vals), "max": max(vals),
                                "mean": round(mean, 6),
                                "stddev": round(variance ** 0.5, 6),
                                "count": n, "window_s": seconds}
        return result

    def series(self, name, limit=500):
        with self._lock:
            return list(self.history.get(name, []))[-limit:]

    def correlate(self, name_a, name_b, window_s=60.0):
        """Pearson correlation between two signals over the last window_s seconds.

        Returns None if either signal has fewer than 2 samples in the window.
        Samples are interpolated at the timestamps of signal A.
        """
        cutoff = time.time() - window_s
        with self._lock:
            hist_a = [(t, v) for t, v in self.history.get(name_a, []) if t >= cutoff]
            hist_b = [(t, v) for t, v in self.history.get(name_b, []) if t >= cutoff]
        if len(hist_a) < 2 or len(hist_b) < 2:
            return None
        # Interpolate B values at A's timestamps
        b_times = [t for t, _ in hist_b]
        b_vals = [v for _, v in hist_b]
        a_times = [t for t, _ in hist_a]
        a_vals = [v for _, v in hist_a]

        def _interp(t, ts, vs):
            if t <= ts[0]:
                return vs[0]
            if t >= ts[-1]:
                return vs[-1]
            for i in range(len(ts) - 1):
                if ts[i] <= t <= ts[i + 1]:
                    frac = (t - ts[i]) / (ts[i + 1] - ts[i])
                    return vs[i] + frac * (vs[i + 1] - vs[i])
            return vs[-1]

        b_interp = [_interp(t, b_times, b_vals) for t in a_times]
        n = len(a_vals)
        mean_a = sum(a_vals) / n
        mean_b = sum(b_interp) / n
        cov = sum((a - mean_a) * (b - mean_b) for a, b in zip(a_vals, b_interp)) / n
        std_a = (sum((a - mean_a) ** 2 for a in a_vals) / n) ** 0.5
        std_b = (sum((b - mean_b) ** 2 for b in b_interp) / n) ** 0.5
        if std_a == 0 or std_b == 0:
            return None
        r = cov / (std_a * std_b)
        return round(max(-1.0, min(1.0, r)), 6)


_MISSING = object()


def _decode(msg, data):
    from opensdv.core.dbc import decode
    return decode(msg, data)
