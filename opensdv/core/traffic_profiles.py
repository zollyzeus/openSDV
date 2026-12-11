"""Synthetic CAN traffic profiles: inject CAN frames at a specified rate.

A profile specifies:
  id        — str (hex, 1–29 bit)
  data      — hex string (up to 64 bytes for CAN FD, 8 for classic)
  rate_fps  — frames per second (0 < rate <= 10000)
  duration_s — how long to run; 0 means run until stop() is called

Profiles run in daemon threads. The channel listener chain is driven exactly
as if the frame arrived from the bus, so all signal decoding, alert checks and
recordings see the injected traffic.
"""
import secrets
import threading
import time


class TrafficProfileStore:
    def __init__(self):
        self._profiles = {}   # profile_id -> spec dict
        self._threads = {}    # profile_id -> _Runner
        self._lock = threading.Lock()

    # ── CRUD ──────────────────────────────────────────────────────────────────

    def add(self, spec, channels=None):
        """Validate and store a new profile. Returns the stored spec."""
        can_id = spec.get("id")
        data_hex = (spec.get("data") or "").strip()
        rate = spec.get("rate_fps")
        duration = spec.get("duration_s", 0)

        if can_id is None:
            raise ValueError("id is required")
        try:
            can_id_int = int(str(can_id), 16)
        except (ValueError, TypeError):
            raise ValueError("id must be a hex integer string")
        if not (0 <= can_id_int <= 0x1FFFFFFF):
            raise ValueError("id out of range (0–0x1FFFFFFF)")

        if not data_hex:
            raise ValueError("data is required")
        try:
            data_bytes = bytes.fromhex(data_hex)
        except ValueError:
            raise ValueError("data must be a hex string")
        if len(data_bytes) > 64:
            raise ValueError("data exceeds 64 bytes")

        if rate is None:
            raise ValueError("rate_fps is required")
        try:
            rate = float(rate)
        except (TypeError, ValueError):
            raise ValueError("rate_fps must be a number")
        if not (0 < rate <= 10000):
            raise ValueError("rate_fps must be in (0, 10000]")

        try:
            duration = float(duration)
        except (TypeError, ValueError):
            raise ValueError("duration_s must be a number")
        if duration < 0:
            raise ValueError("duration_s must be >= 0")

        profile = {
            "profile_id": "tp_" + secrets.token_hex(4),
            "id": hex(can_id_int),
            "data": data_hex.lower(),
            "rate_fps": rate,
            "duration_s": duration,
            "created": time.time(),
        }
        with self._lock:
            self._profiles[profile["profile_id"]] = profile
        if channels is not None:
            self._start_runner(profile, channels)
        return profile

    def remove(self, profile_id, wait=False):
        with self._lock:
            if profile_id not in self._profiles:
                return False
            del self._profiles[profile_id]
            runner = self._threads.pop(profile_id, None)
        if runner:
            runner.stop()
            if wait:
                runner.join(timeout=2.0)
        return True

    def list_all(self):
        with self._lock:
            return [dict(p) for p in self._profiles.values()]

    def get(self, profile_id):
        with self._lock:
            p = self._profiles.get(profile_id)
            return dict(p) if p else None

    # ── runner control ────────────────────────────────────────────────────────

    def start(self, profile_id, channels):
        """(Re)start background injection for an existing profile."""
        with self._lock:
            profile = self._profiles.get(profile_id)
            if profile is None:
                return False
            existing = self._threads.get(profile_id)
        if existing and existing.is_alive():
            return True  # already running
        self._start_runner(profile, channels)
        return True

    def stop(self, profile_id):
        """Stop background injection for a profile."""
        with self._lock:
            runner = self._threads.pop(profile_id, None)
        if runner:
            runner.stop()
            return True
        return False

    def status(self, profile_id):
        """Return {state, sent, elapsed_s} or None if not found."""
        with self._lock:
            profile = self._profiles.get(profile_id)
            runner = self._threads.get(profile_id)
        if profile is None:
            return None
        if runner is None:
            return {"state": "stopped", "sent": 0, "elapsed_s": 0.0}
        return runner.status()

    # ── internal ──────────────────────────────────────────────────────────────

    def _start_runner(self, profile, channels):
        runner = _Runner(profile, channels)
        runner.start()
        with self._lock:
            self._threads[profile["profile_id"]] = runner

    def _reap_finished(self):
        """Remove finished runners (called lazily)."""
        with self._lock:
            done = [pid for pid, r in self._threads.items() if not r.is_alive()]
            for pid in done:
                del self._threads[pid]


class _Runner(threading.Thread):
    def __init__(self, profile, channels):
        super().__init__(daemon=True)
        self._profile = profile
        self._channels = channels
        self._stop_event = threading.Event()
        self._sent = 0
        self._start_time = None

    def stop(self):
        self._stop_event.set()

    def status(self):
        state = "running" if self.is_alive() else "stopped"
        elapsed = (time.time() - self._start_time) if self._start_time else 0.0
        return {"state": state, "sent": self._sent, "elapsed_s": round(elapsed, 3)}

    def run(self):
        profile = self._profile
        interval = 1.0 / profile["rate_fps"]
        duration = profile["duration_s"]
        can_id = int(profile["id"], 16)
        data_hex = profile["data"]

        self._start_time = time.time()
        deadline = self._start_time + duration if duration > 0 else float("inf")

        while not self._stop_event.is_set():
            now = time.time()
            if now >= deadline:
                break
            entry = {
                "time": now,
                "id": can_id,
                "data": data_hex,
                "bus": "synthetic",
                "channel": 0,
                "dlc": len(bytes.fromhex(data_hex)),
                "flags": 0,
            }
            try:
                self._channels.dispatch(entry)
            except Exception:
                pass
            self._sent += 1
            # Sleep until next frame time
            sleep_for = interval - (time.time() - now)
            if sleep_for > 0:
                self._stop_event.wait(timeout=sleep_for)
