"""In-process OBD-II simulation session registry."""
import uuid

obd_sessions = {}  # session_id -> _ObdSession


class _ObdSession:
    def __init__(self, channel, pids):
        self.session_id = "obd_" + uuid.uuid4().hex[:6]
        self.channel = channel
        self._pids = pids  # {pid_int: value}
        self._server = None

    def start(self):
        from opensdv.protocols.obdii import ObdServer, PIDS as PID_TABLE
        self._server = ObdServer(self.channel)
        for pid_raw, val in self._pids.items():
            try:
                pid = int(pid_raw)
                if pid in PID_TABLE:
                    self._server.set_value(pid, val)
            except (TypeError, ValueError):
                pass
        self._server.start()

    def stop(self):
        if self._server:
            try:
                self._server.stop()
            except Exception:
                pass
            self._server = None

    def describe(self):
        return {"session_id": self.session_id, "channel": self.channel,
                "running": self._server is not None,
                "pid_count": len(self._pids)}
