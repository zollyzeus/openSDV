"""CAPL-style diagnostics API for openSDV scripts.

Mirrors the CANoe DiagnosticTester and Diagnostic CAPL functions:
  DiagSendRequest(service)       — send a UDS request and get the raw response
  DiagGetLastResponse()          — get the last response bytes
  DiagGetLastResponseCode()      — get the last NRC (0 = positive)
  DiagReadDtcByStatus(mask)      — 0x19/0x02 — returns list of (dtc_code, status)
  DiagReadDtcCount(mask)         — 0x19/0x01 — returns int count
  DiagReadSupportedDtcs()        — 0x19/0x0A
  DiagClearDtc(group)            — 0x14 — clears DTCs (group: 0xFFFFFF for all)
  DiagReadDID(did)               — 0x22 — returns bytes data
  DiagWriteDID(did, data)        — 0x2E — writes data to a DID
  DiagSessionControl(session_id) — 0x10
  DiagEcuReset(reset_type)       — 0x11

The API works with any UdsClient-compatible backend (send/receive bytes over ISO-TP).
For testing without a real ECU, use DiagLoopback with a UdsServer.
"""
from __future__ import annotations
from typing import List, Optional, Tuple


class DiagError(Exception):
    """A diagnostic request failed with a negative response."""
    def __init__(self, service_id: int, nrc: int):
        self.service_id = service_id
        self.nrc = nrc
        super().__init__(f"Service 0x{service_id:02X} failed: NRC 0x{nrc:02X}")


class DiagClient:
    """CAPL-style diagnostics client wrapping a UdsClient-compatible backend.

    backend must have a request(payload: bytes) -> bytes method.
    """

    def __init__(self, backend):
        self._be = backend
        self._last_response: bytes = b""
        self._last_nrc: int = 0

    # ---- raw request -------------------------------------------------------

    def send_request(self, payload: bytes) -> bytes:
        resp = self._be.request(payload)
        self._last_response = resp
        if resp and resp[0] == 0x7F and len(resp) >= 3:
            self._last_nrc = resp[2]
        else:
            self._last_nrc = 0
        return resp

    def get_last_response(self) -> bytes:
        return self._last_response

    def get_last_nrc(self) -> int:
        return self._last_nrc

    def _positive(self, payload: bytes, expected_sid: int) -> bytes:
        resp = self.send_request(payload)
        if not resp:
            raise DiagError(expected_sid, 0x00)
        if resp[0] == 0x7F:
            raise DiagError(expected_sid, resp[2] if len(resp) >= 3 else 0x00)
        return resp

    # ---- 0x10 DiagnosticSessionControl -------------------------------------

    def session_control(self, session_id: int) -> bytes:
        return self._positive(bytes([0x10, session_id]), 0x10)

    # ---- 0x11 ECUReset -----------------------------------------------------

    def ecu_reset(self, reset_type: int = 0x01) -> bytes:
        return self._positive(bytes([0x11, reset_type]), 0x11)

    # ---- 0x14 ClearDiagnosticInformation -----------------------------------

    def clear_dtc(self, group: int = 0xFFFFFF) -> bool:
        try:
            self._positive(bytes([0x14]) + group.to_bytes(3, "big"), 0x14)
            return True
        except DiagError:
            return False

    # ---- 0x19 ReadDTCInformation -------------------------------------------

    def read_dtc_count(self, mask: int = 0xFF) -> int:
        resp = self._positive(bytes([0x19, 0x01, mask]), 0x19)
        # Response: 59 01 DTC_format count_high count_low
        if len(resp) >= 6:
            return (resp[4] << 8) | resp[5]
        return 0

    def read_dtc_by_status(self, mask: int = 0xFF) -> List[Tuple[int, int]]:
        resp = self._positive(bytes([0x19, 0x02, mask]), 0x19)
        # Response: 59 02 format [dtc(3) status(1)]*
        result = []
        i = 3
        while i + 3 < len(resp):
            code = int.from_bytes(resp[i:i + 3], "big")
            status = resp[i + 3]
            result.append((code, status))
            i += 4
        return result

    def read_supported_dtcs(self) -> List[Tuple[int, int]]:
        resp = self._positive(bytes([0x19, 0x0A]), 0x19)
        result = []
        i = 3
        while i + 3 < len(resp):
            code = int.from_bytes(resp[i:i + 3], "big")
            status = resp[i + 3]
            result.append((code, status))
            i += 4
        return result

    def read_first_failed_dtc(self) -> Optional[Tuple[int, int]]:
        resp = self._positive(bytes([0x19, 0x0F]), 0x19)
        if len(resp) >= 7:
            code = int.from_bytes(resp[3:6], "big")
            return (code, resp[6])
        return None

    def read_permanent_dtcs(self) -> List[Tuple[int, int]]:
        resp = self._positive(bytes([0x19, 0x17]), 0x19)
        result = []
        i = 3
        while i + 3 < len(resp):
            code = int.from_bytes(resp[i:i + 3], "big")
            status = resp[i + 3]
            result.append((code, status))
            i += 4
        return result

    # ---- 0x22 ReadDataByIdentifier -----------------------------------------

    def read_did(self, did: int) -> bytes:
        resp = self._positive(bytes([0x22, did >> 8, did & 0xFF]), 0x22)
        return resp[3:]  # skip 62 DID_high DID_low

    # ---- 0x2E WriteDataByIdentifier ----------------------------------------

    def write_did(self, did: int, data: bytes) -> bool:
        try:
            self._positive(bytes([0x2E, did >> 8, did & 0xFF]) + data, 0x2E)
            return True
        except DiagError:
            return False

    # ---- 0x19/0x04 DTC snapshot record ------------------------------------

    def read_snapshot(self, dtc_code: int, record_num: int = 0xFF) -> bytes:
        """0x19/0x04: Read DTC snapshot record by DTC number. Returns raw response."""
        payload = bytes([0x19, 0x04]) + dtc_code.to_bytes(3, "big") + bytes([record_num])
        return self._positive(payload, 0x19)

    # ---- 0x19/0x06 DTC extended data record --------------------------------

    def read_extended_data(self, dtc_code: int, ext_num: int = 0xFF) -> bytes:
        """0x19/0x06: Read DTC extended data record. Returns raw response."""
        payload = bytes([0x19, 0x06]) + dtc_code.to_bytes(3, "big") + bytes([ext_num])
        return self._positive(payload, 0x19)

    # ---- 0x31 RoutineControl -----------------------------------------------

    def start_routine(self, rid: int, data: bytes = b"") -> bytes:
        """0x31/0x01: Start a routine. Returns the positive response payload."""
        payload = bytes([0x31, 0x01, rid >> 8, rid & 0xFF]) + data
        return self._positive(payload, 0x31)

    def stop_routine(self, rid: int, data: bytes = b"") -> bytes:
        """0x31/0x02: Stop a routine. Returns the positive response payload."""
        payload = bytes([0x31, 0x02, rid >> 8, rid & 0xFF]) + data
        return self._positive(payload, 0x31)

    def get_routine_results(self, rid: int) -> bytes:
        """0x31/0x03: Request routine results. Returns the positive response payload."""
        payload = bytes([0x31, 0x03, rid >> 8, rid & 0xFF])
        return self._positive(payload, 0x31)

    # ---- 0x34/0x36/0x37 Flash download ------------------------------------

    def download_flash(self, addr: int, data: bytes) -> bool:
        """0x34/0x36/0x37: Full RequestDownload → TransferData → RequestTransferExit sequence."""
        size = len(data)
        req34 = bytes([0x34, 0x00, 0x44]) + addr.to_bytes(4, "big") + size.to_bytes(4, "big")
        try:
            resp = self._positive(req34, 0x34)
        except DiagError:
            return False
        # max block payload = max block length - 2 (service byte + seq byte)
        max_block_len = int.from_bytes(resp[2:4], "big") if len(resp) >= 4 else 258
        max_payload = max(1, max_block_len - 2)
        offset, seq = 0, 1
        while offset < size:
            chunk = data[offset:offset + max_payload]
            try:
                self._positive(bytes([0x36, seq]) + chunk, 0x36)
            except DiagError:
                return False
            offset += len(chunk)
            seq = (seq % 0xFF) + 1
        try:
            self._positive(bytes([0x37]), 0x37)
            return True
        except DiagError:
            return False

    # ---- 0x27 SecurityAccess -----------------------------------------------

    def security_access(self, seed_fn=None) -> bool:
        """Request seed, compute key with seed_fn (default: xor-demo algorithm), send key."""
        if seed_fn is None:
            try:
                from opensdv.protocols.security import get as _get_sec
                seed_fn = _get_sec("xor-demo")
            except Exception:
                seed_fn = lambda s: s ^ 0x5A3C
        resp = self._positive(bytes([0x27, 0x01]), 0x27)
        if len(resp) < 4:
            return False
        seed = int.from_bytes(resp[2:4], "big")
        key = seed_fn(seed)
        try:
            self._positive(bytes([0x27, 0x02]) + key.to_bytes(2, "big"), 0x27)
            return True
        except DiagError:
            return False


class DiagLoopback:
    """UdsClient-compatible loopback using an in-process UdsServer (no sockets needed)."""

    def __init__(self, server):
        self._server = server

    def request(self, payload: bytes) -> bytes:
        return self._server.handle(payload)

    def close(self):
        pass


class _DoipBackend:
    """Adapts openSDV DiagSession.uds_raw() to the DiagClient backend interface."""

    def __init__(self, session):
        self._session = session

    def request(self, payload: bytes) -> bytes:
        return self._session.uds_raw(payload.hex())

    def close(self):
        self._session.close()


class CaplDiagBridge:
    """CAPL diagSendRequest / diagGetLastResponse wired to openSDV's DoIP stack.

    Provides a synchronous bridge so CAPL test scripts can call:
        diagSendRequest(addr, service, data...)
        diagGetLastResponse()
        diagReadDID(addr, did)
        diagWriteDID(addr, did, data...)

    Usage inside a CAPL test translated to Python:
        _rt.diag_send_request(0x0001, 0x10, 0x03)   # 0x10 extended session
        sid, data = _rt.diag_get_response()
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 13400):
        from opensdv.diaglib import DiagSession
        self._diag_session = DiagSession(host, port)
        self._client = DiagClient(_DoipBackend(self._diag_session))

    def diag_send_request(self, logical_addr: int, service_id: int, *data_bytes: int) -> bytes:
        """Send a raw UDS request; store response internally for diag_get_response()."""
        payload = bytes([service_id] + list(data_bytes))
        return self._client.send_request(payload)

    def diag_get_response(self, timeout_ms: int = 2000) -> tuple:
        """Return (response_sid, data_bytes) from the last diagSendRequest, or raise DiagError on NRC."""
        resp = self._client.get_last_response()
        if not resp:
            raise TimeoutError("diag_get_response: no response stored (call diag_send_request first)")
        nrc = self._client.get_last_nrc()
        if nrc:
            raise DiagError(resp[1] if len(resp) > 1 else 0, nrc)
        return (resp[0], resp[1:])

    def diag_read_did(self, logical_addr: int, did: int) -> bytes:
        """0x22 ReadDataByIdentifier — returns data bytes for the DID."""
        return self._client.read_did(did)

    def diag_write_did(self, logical_addr: int, did: int, *data_bytes: int) -> bool:
        """0x2E WriteDataByIdentifier — returns True on positive response."""
        return self._client.write_did(did, bytes(data_bytes))

    def diag_session_control(self, session_id: int) -> bytes:
        """0x10 DiagnosticSessionControl."""
        return self._client.session_control(session_id)

    def diag_security_access(self, seed_fn=None) -> bool:
        """Full 0x27 SecurityAccess seed/key exchange. Returns True on unlock."""
        return self._client.security_access(seed_fn)

    def close(self):
        try:
            self._diag_session.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
