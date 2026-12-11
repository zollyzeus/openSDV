"""CAN fault confinement: transmit and receive error counters and the error-active, error-passive and
bus-off states, following the ISO 11898-1 counter rules.

This models the counters and their effect on transmission. It does not put error frames on the wire,
because a virtual bus (vcan) carries no physical error signalling. Injection is done with `tx_error`.

Auto bus-off recovery: on a real CAN bus, after entering Bus-Off a node waits for 128 occurrences of
11 consecutive recessive bits before it re-integrates. At 500 kbps that is about 2.8 ms per sequence
→ ~360 ms total. The simulation uses a configurable `recovery_time_ms` (default 360 ms) and calls an
optional `on_recovery` callback when the counter resets.
"""
import threading
import time
from typing import Callable, Optional

ACTIVE, PASSIVE, BUS_OFF = "error-active", "error-passive", "bus-off"

# ISO 11898-1: 128 sequences of 11 recessive bits at 500 kbps ≈ 360 ms
_DEFAULT_RECOVERY_MS = 360


class FaultConfinement:
    """CAN error counter model with optional automatic Bus-Off recovery.

    Parameters
    ----------
    recovery_time_ms : int or None
        If set, automatically recover from Bus-Off after this many milliseconds
        (simulates 128 × 11 recessive-bit sequences). None disables auto-recovery.
    on_recovery : callable or None
        Called with no arguments when auto-recovery fires.
    """

    def __init__(self, recovery_time_ms: Optional[int] = None,
                 on_recovery: Optional[Callable] = None):
        self.tec = 0
        self.rec = 0
        self.state = ACTIVE
        self.history = []  # (event, state) transitions, newest last
        self._lock = threading.Lock()
        self._recovery_time = recovery_time_ms / 1000.0 if recovery_time_ms is not None else None
        self._on_recovery = on_recovery
        self._busoff_since: Optional[float] = None
        self._recovery_thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------
    # Error injection
    # ------------------------------------------------------------------

    def tx_error(self, count: int = 1) -> str:
        """Increment TEC by 8 per error (ISO 11898-1 rule 1)."""
        with self._lock:
            for _ in range(count):
                if self.state != BUS_OFF:
                    self.tec += 8
            return self._update()

    def tx_ok(self) -> str:
        """Decrement TEC by 1 on successful transmission."""
        with self._lock:
            if self.tec > 0:
                self.tec -= 1
            return self._update()

    def rx_error(self, count: int = 1) -> str:
        """Increment REC (ISO 11898-1 rule 3)."""
        with self._lock:
            self.rec += count
            return self._update()

    def rx_ok(self) -> str:
        """Decrement REC by 1 on successful reception (min 0)."""
        with self._lock:
            if self.rec > 0:
                self.rec -= 1
            return self._update()

    # ------------------------------------------------------------------
    # Manual recovery
    # ------------------------------------------------------------------

    def recover(self) -> str:
        """Manually trigger Bus-Off recovery (resets both counters)."""
        with self._lock:
            self.tec = 0
            self.rec = 0
            self._busoff_since = None
            return self._update()

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def snapshot(self) -> dict:
        with self._lock:
            busoff_age = None
            if self._busoff_since is not None:
                busoff_age = round(time.monotonic() - self._busoff_since, 3)
            return {
                "tec": self.tec,
                "rec": self.rec,
                "state": self.state,
                "busoff_age_s": busoff_age,
                "auto_recovery_s": self._recovery_time,
                "history": [{"event": e, "state": s} for e, s in self.history[-10:]],
            }

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _update(self) -> str:
        new = BUS_OFF if self.tec >= 256 else PASSIVE if (self.tec >= 128 or self.rec >= 128) else ACTIVE
        if new != self.state:
            self.history.append((f"tec={self.tec} rec={self.rec}", new))
            del self.history[:-50]
        prev = self.state
        self.state = new
        if new == BUS_OFF and prev != BUS_OFF:
            self._busoff_since = time.monotonic()
            if self._recovery_time is not None:
                self._start_recovery_timer()
        elif new != BUS_OFF:
            self._busoff_since = None
        return new

    def _start_recovery_timer(self):
        # Only one timer at a time
        if self._recovery_thread and self._recovery_thread.is_alive():
            return
        t = threading.Thread(target=self._recovery_worker, daemon=True)
        self._recovery_thread = t
        t.start()

    def _recovery_worker(self):
        time.sleep(self._recovery_time)
        with self._lock:
            if self.state == BUS_OFF:
                self.tec = 0
                self.rec = 0
                self._busoff_since = None
                self._update()
        if self._on_recovery:
            self._on_recovery()
