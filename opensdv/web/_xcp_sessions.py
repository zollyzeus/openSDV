"""In-process XCP session registry for REST endpoints."""
import uuid

xcp_sessions = {}  # session_id -> _XcpSession


class _XcpSession:
    def __init__(self, host, port):
        self.session_id = "xcp_" + uuid.uuid4().hex[:6]
        self.host = host
        self.port = port
        self._master = None

    def connect(self):
        from opensdv.protocols.xcp import XcpMaster
        self._master = XcpMaster(self.host, self.port)
        self._master.connect()

    def disconnect(self):
        if self._master:
            try:
                self._master.disconnect()
            except Exception:
                pass
            self._master = None

    def read(self, address, length):
        return self._master.short_upload(address, length)

    def write(self, address, data):
        self._master.short_download(address, data)

    def get_daq_events(self, clear: bool = True) -> list:
        """Return buffered DAQ DTO events as list of dicts; optionally clear the buffer."""
        if self._master is None:
            return []
        dtos = self._master.take_dtos() if clear else list(self._master._dtos)
        events = []
        for ts, pid, data, ts_us in dtos:
            events.append({
                "pid": pid,
                "timestamp": ts,
                "ts_us": ts_us,
                "data_hex": data.hex() if isinstance(data, (bytes, bytearray)) else str(data),
            })
        return events

    def describe(self):
        return {"session_id": self.session_id, "host": self.host, "port": self.port,
                "connected": self._master is not None}
