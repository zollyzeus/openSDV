"""In-process CalSession registry for calibration REST endpoints."""
import uuid

cal_sessions = {}  # session_id -> _CalSession


class _CalSession:
    def __init__(self, a2l_text: str = "", xcp_host: str = "", xcp_port: int = 17725):
        self.session_id = "cal_" + uuid.uuid4().hex[:6]
        self.a2l_text = a2l_text
        self.xcp_host = xcp_host
        self.xcp_port = xcp_port
        self._session = None
        self._build()

    def _build(self):
        from opensdv.calibration.session import CalSession
        xcp_master = None
        if self.xcp_host:
            from opensdv.protocols.xcp import XcpMaster
            xcp_master = XcpMaster(self.xcp_host, self.xcp_port)
            try:
                xcp_master.connect()
            except Exception:
                xcp_master = None
        self._session = CalSession(self.a2l_text, xcp_master=xcp_master)

    def load_a2l(self, a2l_text: str):
        self.a2l_text = a2l_text
        self._build()

    def get_map(self, name: str) -> dict:
        x_axis, y_axis, values = self._session.get_map(name)
        return {"name": name, "x_axis": x_axis, "y_axis": y_axis, "values": values}

    def set_map(self, name: str, x_axis: list, y_axis: list, values: list):
        self._session.set_map(name, x_axis, y_axis, values)

    def get_curve(self, name: str) -> dict:
        axis, values = self._session.get_curve(name)
        return {"name": name, "axis": axis, "values": values}

    def set_curve(self, name: str, axis: list, values: list):
        self._session.set_curve(name, axis, values)

    def read_measurement(self, name: str) -> float:
        return self._session.read_measurement(name)

    def write_characteristic(self, name: str, value: float):
        self._session.write_characteristic(name, value)

    def characteristics(self) -> dict:
        return self._session.characteristics()

    def measurements(self) -> dict:
        return self._session.measurements()

    def to_cdfx_xml(self) -> str:
        """Export session values to CDFX XML string."""
        return self._session.to_cdfx().to_xml_string()

    def from_cdfx_xml(self, xml_text: str):
        """Import values from CDFX XML string into session."""
        from opensdv.calibration.cdfx import CdfxFile
        cdfx = CdfxFile.from_xml_string(xml_text)
        self._session.from_cdfx(cdfx)

    def describe(self) -> dict:
        return {
            "session_id": self.session_id,
            "xcp_host": self.xcp_host,
            "xcp_port": self.xcp_port,
            "a2l_loaded": bool(self.a2l_text),
            "characteristic_count": len(self._session.characteristics()),
            "measurement_count": len(self._session.measurements()),
        }
