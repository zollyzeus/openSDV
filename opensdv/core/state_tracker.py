"""Signal state tracker: maintains the last-known value and change history per signal.

Usage::

    tracker = StateTracker()
    tracker.update("EngineRPM", 1500.0, timestamp=0.1)
    tracker.update("EngineRPM", 1600.0, timestamp=0.2)

    tracker.get("EngineRPM")           # 1600.0 (latest value)
    tracker.history("EngineRPM")       # [(0.1, 1500.0), (0.2, 1600.0)]
    tracker.transitions("EngineRPM")   # list of (ts_before, ts_after, old_val, new_val) for changes

Optionally, a threshold can be specified: only changes larger than `threshold` are recorded
as transitions (useful for noisy analog signals).
"""
from __future__ import annotations
import threading
from collections import deque
from typing import Any, Dict, List, Optional, Tuple


class StateTracker:
    """Tracks the last-known value and change history for named signals."""

    def __init__(self, max_history: int = 1000, threshold: float = 0.0):
        self._lock = threading.Lock()
        self._state: Dict[str, Any] = {}           # name → last value
        self._timestamps: Dict[str, float] = {}    # name → last timestamp
        self._history: Dict[str, deque] = {}       # name → deque of (ts, value)
        self._transitions: Dict[str, list] = {}    # name → list of (ts_b, ts_a, old, new)
        self._max_history = max_history
        self._threshold = threshold

    def update(self, name: str, value: Any, timestamp: float = 0.0):
        """Record a new value for a signal."""
        with self._lock:
            old = self._state.get(name)
            self._state[name] = value
            self._timestamps[name] = timestamp

            if name not in self._history:
                self._history[name] = deque(maxlen=self._max_history)
                self._transitions[name] = []

            self._history[name].append((timestamp, value))

            # Record a transition if value changed beyond threshold
            if old is not None:
                try:
                    diff = abs(float(value) - float(old))
                except (TypeError, ValueError):
                    diff = float("inf") if value != old else 0.0
                if diff > self._threshold:
                    ts_before = self._timestamps.get(name, timestamp)
                    self._transitions[name].append((ts_before, timestamp, old, value))
                    # Keep only the last max_history transitions
                    if len(self._transitions[name]) > self._max_history:
                        self._transitions[name] = self._transitions[name][-self._max_history:]

    def get(self, name: str, default: Any = None) -> Any:
        """Return the most recent value for a signal."""
        with self._lock:
            return self._state.get(name, default)

    def timestamp(self, name: str) -> Optional[float]:
        """Return the timestamp of the most recent update for a signal."""
        with self._lock:
            return self._timestamps.get(name)

    def names(self) -> List[str]:
        """Return all tracked signal names."""
        with self._lock:
            return list(self._state.keys())

    def snapshot(self) -> Dict[str, Any]:
        """Return a copy of the current state dict {name: last_value}."""
        with self._lock:
            return dict(self._state)

    def history(self, name: str) -> List[Tuple[float, Any]]:
        """Return the full value history [(timestamp, value), ...] for a signal."""
        with self._lock:
            return list(self._history.get(name, []))

    def transitions(self, name: str) -> List[Tuple[float, float, Any, Any]]:
        """Return [(ts_before, ts_after, old_value, new_value), ...] for a signal."""
        with self._lock:
            return list(self._transitions.get(name, []))

    def clear(self, name: Optional[str] = None):
        """Clear state and history. If name is given, clear only that signal."""
        with self._lock:
            if name:
                self._state.pop(name, None)
                self._timestamps.pop(name, None)
                self._history.pop(name, None)
                self._transitions.pop(name, None)
            else:
                self._state.clear()
                self._timestamps.clear()
                self._history.clear()
                self._transitions.clear()

    def update_from_dict(self, signals: Dict[str, Any], timestamp: float = 0.0):
        """Bulk update from a {name: value} dict (e.g. from a decoded CAN frame)."""
        for name, value in signals.items():
            self.update(name, value, timestamp)
