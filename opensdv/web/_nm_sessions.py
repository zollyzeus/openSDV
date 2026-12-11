"""In-process NM instance registry."""
import uuid

nm_sessions = {}  # session_id -> _NmSession


class _NmSession:
    def __init__(self, channel, nodes, cycle_ms=50, sleep_timeout_ms=300):
        self.session_id = "nm_" + uuid.uuid4().hex[:6]
        self.channel = channel
        self._started = False
        from opensdv.protocols.nm import NetworkManagement
        self.nm = NetworkManagement(channel, nodes, cycle_ms=cycle_ms,
                                    sleep_timeout_ms=sleep_timeout_ms)

    def start(self):
        if not self._started:
            self.nm.start()
            self._started = True

    def stop(self):
        if self._started:
            try:
                self.nm.stop()
            except Exception:
                pass
            self._started = False

    def describe(self):
        snap = self.nm.snapshot()
        return {"session_id": self.session_id, "channel": self.channel,
                "running": self._started, **snap}
