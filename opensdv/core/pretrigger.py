"""Pre-trigger buffer: a time-based ring buffer of frames/events.

Keeps a rolling window of the most recent N milliseconds (or N frames) in memory.
When a trigger condition fires, the pre-trigger content is frozen and returned,
so the recording includes data from before the trigger event.

Usage::

    buf = PreTriggerBuffer(window_ms=200)      # keep last 200 ms
    buf.push({"time": 0.001, "id": 0x100, "data": "aabb"})
    buf.push({"time": 0.100, "id": 0x200, "data": "ccdd"})

    # trigger fires at t=0.150
    pre = buf.freeze(trigger_time=0.150)       # returns frames from [0.150-0.200, 0.150]
    post = []
    # ... continue recording into post
    all_frames = pre + post

Alternatively cap by frame count::

    buf = PreTriggerBuffer(max_frames=500)
"""
from __future__ import annotations
import collections
import threading
from typing import Any, Callable, Dict, List, Optional


class PreTriggerBuffer:
    """Rolling ring buffer for pre-trigger trace capture.

    Parameters
    ----------
    window_ms : float
        Keep frames within this many milliseconds before the latest frame.
        Set to 0 to disable time-based eviction.
    max_frames : int
        Maximum number of frames to keep. Set to 0 for unlimited (up to window_ms).
    """

    def __init__(self, window_ms: float = 0.0, max_frames: int = 0):
        self._window_s = window_ms / 1000.0
        self._max_frames = max_frames or 100_000
        self._buf: collections.deque = collections.deque()
        self._lock = threading.Lock()
        self._frozen: Optional[List[Any]] = None
        self._trigger_condition: Optional[Callable[[Any], bool]] = None

    def set_trigger(self, condition: Callable[[Any], bool]):
        """Set a trigger condition. When a pushed frame satisfies it, freeze() is called automatically."""
        self._trigger_condition = condition

    def push(self, frame: Any) -> bool:
        """Push a frame into the buffer. Returns True if the frame triggered the buffer."""
        triggered = False
        with self._lock:
            self._buf.append(frame)
            # Evict old frames by time
            if self._window_s > 0:
                latest_time = _get_time(frame)
                if latest_time is not None:
                    cutoff = latest_time - self._window_s
                    while self._buf and _get_time(self._buf[0]) is not None and _get_time(self._buf[0]) < cutoff:
                        self._buf.popleft()
            # Evict oldest frames if over frame cap
            while len(self._buf) > self._max_frames:
                self._buf.popleft()

        if self._trigger_condition is not None and self._frozen is None:
            if self._trigger_condition(frame):
                trigger_time = _get_time(frame)
                self.freeze(trigger_time)
                triggered = True
        return triggered

    def freeze(self, trigger_time: Optional[float] = None) -> List[Any]:
        """Freeze the buffer and return all stored frames up to trigger_time.

        After freeze(), the buffer continues accepting pushes but the frozen
        pre-trigger window is preserved. Call clear() to reset.
        """
        with self._lock:
            frames = list(self._buf)
        if trigger_time is not None:
            frames = [f for f in frames if _get_time(f) is None or _get_time(f) <= trigger_time]
        self._frozen = frames
        return frames

    def frozen(self) -> Optional[List[Any]]:
        """Return the frozen pre-trigger window (or None if not yet triggered)."""
        return self._frozen

    def is_triggered(self) -> bool:
        return self._frozen is not None

    def clear(self):
        """Reset the buffer and trigger state."""
        with self._lock:
            self._buf.clear()
            self._frozen = None

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)

    def contents(self) -> List[Any]:
        """Return current buffer contents without freezing."""
        with self._lock:
            return list(self._buf)


def _get_time(frame: Any) -> Optional[float]:
    if isinstance(frame, dict):
        return frame.get("time")
    if hasattr(frame, "time"):
        return frame.time
    if hasattr(frame, "timestamp"):
        return frame.timestamp
    return None
