"""Measurement start/stop API for CAPL-like scripts.

Provides functions that scripts can call to control measurement recording:
  measurementStart()     — begin recording
  measurementStop()      — end recording
  getMeasurementState()  — returns "running" | "stopped"
  setTrigger(condition)  — set a trigger condition for pre-trigger capture
  getMeasurementDuration() — elapsed seconds since measurementStart()

The API is stateless from the script's perspective (global singleton per process),
so it can be used directly from CAPL-generated Python without passing context.

Example CAPL-equivalent (generated Python)::

    from opensdv.scripting.measurement_api import _mapi as _meas
    _meas.start()
    ...
    _meas.stop()
    frames = _meas.get_frames()
"""
from __future__ import annotations
import threading
import time
from typing import Any, Callable, Dict, List, Optional


class MeasurementApi:
    """Singleton measurement session controller."""

    def __init__(self):
        self._lock = threading.Lock()
        self._state = "stopped"      # "stopped" | "running" | "triggered"
        self._t_start: Optional[float] = None
        self._t_stop: Optional[float] = None
        self._frames: List[Any] = []
        self._trigger_fn: Optional[Callable] = None
        self._trigger_offset_ms: float = 0.0
        self._listeners: List[Callable[[str], None]] = []

    # ---- control --------------------------------------------------------

    def start(self) -> str:
        with self._lock:
            if self._state == "running":
                return "already_running"
            self._state = "running"
            self._t_start = time.monotonic()
            self._t_stop = None
            self._frames = []
        self._notify("start")
        return "ok"

    def stop(self) -> str:
        with self._lock:
            if self._state == "stopped":
                return "already_stopped"
            self._state = "stopped"
            self._t_stop = time.monotonic()
        self._notify("stop")
        return "ok"

    def reset(self):
        with self._lock:
            self._state = "stopped"
            self._t_start = self._t_stop = None
            self._frames = []
            self._trigger_fn = None

    # ---- query ----------------------------------------------------------

    def state(self) -> str:
        with self._lock:
            return self._state

    def is_running(self) -> bool:
        return self.state() == "running"

    def duration(self) -> float:
        """Elapsed seconds since start(), or total duration if already stopped."""
        with self._lock:
            if self._t_start is None:
                return 0.0
            end = self._t_stop if self._t_stop is not None else time.monotonic()
            return end - self._t_start

    # ---- frame collection (for in-process replay / test) ----------------

    def push_frame(self, frame: Any):
        """Push a frame into the internal collection while running."""
        with self._lock:
            if self._state != "running":
                return
            self._frames.append(frame)

    def get_frames(self) -> List[Any]:
        with self._lock:
            return list(self._frames)

    # ---- trigger --------------------------------------------------------

    def set_trigger(self, condition: Callable[[Any], bool],
                    pre_trigger_ms: float = 0.0):
        """Set a trigger condition. When a pushed frame satisfies it, state → triggered."""
        with self._lock:
            self._trigger_fn = condition
            self._trigger_offset_ms = pre_trigger_ms

    def check_trigger(self, frame: Any) -> bool:
        """Call from the frame source: returns True if trigger fired."""
        fired = False
        with self._lock:
            if self._state == "running" and self._trigger_fn is not None:
                if self._trigger_fn(frame):
                    self._state = "triggered"
                    fired = True
        if fired:
            self._notify("trigger")
        return fired

    # ---- listeners -------------------------------------------------------

    def add_listener(self, fn: Callable[[str], None]):
        """Register a callback(event: str) for "start", "stop", "trigger"."""
        with self._lock:
            self._listeners.append(fn)

    def remove_listener(self, fn: Callable[[str], None]):
        with self._lock:
            self._listeners = [l for l in self._listeners if l is not fn]

    def _notify(self, event: str):
        listeners = []
        with self._lock:
            listeners = list(self._listeners)
        for fn in listeners:
            try:
                fn(event)
            except Exception:
                pass


# Global singleton used by generated CAPL code
_mapi = MeasurementApi()


# ---- CAPL-compatible free functions ----------------------------------------

def measurementStart() -> str:
    return _mapi.start()


def measurementStop() -> str:
    return _mapi.stop()


def getMeasurementState() -> str:
    return _mapi.state()


def getMeasurementDuration() -> float:
    return _mapi.duration()


def setTrigger(condition: Callable, pre_trigger_ms: float = 0.0):
    _mapi.set_trigger(condition, pre_trigger_ms)
