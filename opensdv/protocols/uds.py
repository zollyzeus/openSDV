"""UDS (ISO 14229) over ISO-TP: a simulated ECU server and a tester client.

Services: 0x10 DiagnosticSessionControl, 0x11 ECUReset, 0x14 ClearDTC,
0x19 ReadDTCInformation (sub 0x01/0x02/0x04/0x06/0x0A/0x0F/0x17),
0x22 ReadDataByIdentifier, 0x27 SecurityAccess, 0x2E WriteDataByIdentifier,
0x31 RoutineControl, 0x34 RequestDownload, 0x36 TransferData,
0x37 RequestTransferExit, 0x3E TesterPresent.
"""
import threading
import time

from opensdv.protocols.isotp import IsoTpEndpoint

NEGATIVE = 0x7F
NRC = {0x11: "serviceNotSupported", 0x12: "subFunctionNotSupported", 0x13: "incorrectMessageLengthOrInvalidFormat",
       0x22: "conditionsNotCorrect", 0x31: "requestOutOfRange", 0x33: "securityAccessDenied",
       0x35: "invalidKey", 0x36: "exceedNumberOfAttempts", 0x37: "requiredTimeDelayNotExpired",
       0x78: "requestCorrectlyReceivedResponsePending"}
SUPPORTED = {0x10, 0x11, 0x14, 0x19, 0x22, 0x27, 0x2E, 0x31, 0x34, 0x36, 0x37, 0x3E}
DEFAULT_SESSION = 0x01
PROGRAMMING_SESSION = 0x02
NRC_SESSION_NOT_ALLOWED = 0x7F  # serviceNotSupportedInActiveSession
from opensdv.protocols import security as security_algorithms


class UdsServer:
    """Simulated ECU diagnostic server. Listens on req_id, answers on resp_id (ISO-TP over vcan)."""

    def __init__(self, channel, req_id=0x7E0, resp_id=0x7E8, dids=None, s3_timeout=5.0, flash_base=0x08000000,
                 flash_size=64 * 1024, security="xor-demo", on_reset=None):
        self.on_reset = on_reset  # called after a positive ECUReset response (the vECU restarts)
        self._reset_pending = False
        self.channel = channel
        self.req_id, self.resp_id = req_id, resp_id
        self.dids = {0xF190: b"OPENSDVVIN0000001", 0xF18C: b"SN-0001", **(dids or {})}
        self.s3_timeout = s3_timeout          # session returns to default after this much silence
        self.last_activity = time.monotonic()
        self.flash_base = flash_base
        self.flash = bytearray(b"\xff" * flash_size)  # erased flash reads as 0xFF
        self.download = None                    # active RequestDownload state
        self.dtcs = {}                          # DTC code (int) -> status byte
        self.freeze_frames = {}                 # DTC code -> {record_num -> {did -> bytes}}
        self.session = 0x01
        self.unlocked = False
        self.seed = 0x1234
        self.key_fn = security_algorithms.get(security)
        self.routines = {0x0203: lambda: b"\x00"}  # routine id -> start result bytes
        self.routine_stop_fn = {}                   # routine id -> stop callable (optional)
        self._routine_results = {}                  # routine id -> last start result (for 0x03)
        self.severity = {}                          # DTC code -> (severity_byte, func_unit_byte)
        self.requests = 0
        self._ep = None
        self._thread = None
        self._running = False

    def start(self):
        self._ep = IsoTpEndpoint(self.channel, tx_id=self.resp_id, rx_id=self.req_id, timeout=2.0)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="uds-server")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._ep:
            self._ep.close()
            self._ep = None

    def _loop(self):
        while self._running:
            try:
                req = self._ep.recv(timeout=0.2)
            except Exception:
                req = None
            if req:
                self.requests += 1
                self.last_activity = time.monotonic()
                self._ep.send(self.handle(req))
                if self._reset_pending:
                    self._reset_pending = False
                    self._drop_to_default()
                    if self.on_reset is not None:
                        self.on_reset()
            elif self.session != DEFAULT_SESSION and time.monotonic() - self.last_activity > self.s3_timeout:
                self._drop_to_default()

    def _drop_to_default(self):
        """S3 timeout: back to the default session, security locked, any transfer abandoned."""
        self.session, self.unlocked, self.download = DEFAULT_SESSION, False, None

    def set_dtc(self, code, status=0x09):
        self.dtcs[code] = status

    def _flash_write(self, addr, data):
        offset = addr - self.flash_base
        if offset < 0 or offset + len(data) > len(self.flash):
            raise IndexError("address outside flash")
        self.flash[offset:offset + len(data)] = data

    def flash_read(self, addr, size):
        offset = addr - self.flash_base
        return bytes(self.flash[offset:offset + size])

    def handle(self, req: bytes) -> bytes:
        sid = req[0]
        if sid not in SUPPORTED:
            return bytes([NEGATIVE, sid, 0x11])
        try:
            return self._dispatch(sid, req)
        except IndexError:
            return bytes([NEGATIVE, sid, 0x13])

    def _dispatch(self, sid, req):
        if sid == 0x10:
            sub = req[1]
            if sub not in (0x01, 0x02, 0x03):
                return bytes([NEGATIVE, sid, 0x12])
            self.session = sub
            return bytes([0x50, sub, 0x00, 0x32, 0x01, 0xF4])
        if sid == 0x3E:
            return bytes([0x7E, 0x00])
        if sid == 0x34:
            if self.session != PROGRAMMING_SESSION:
                return bytes([NEGATIVE, sid, NRC_SESSION_NOT_ALLOWED])
            if not self.unlocked:
                return bytes([NEGATIVE, sid, 0x33])
            if req[1] != 0x00 or req[2] != 0x44:
                return bytes([NEGATIVE, sid, 0x31])  # only 4-byte address and 4-byte size supported
            addr = int.from_bytes(req[3:7], "big")
            size = int.from_bytes(req[7:11], "big")
            if addr < self.flash_base or addr + size > self.flash_base + len(self.flash) or size == 0:
                return bytes([NEGATIVE, sid, 0x31])
            self.download = {"addr": addr, "size": size, "received": 0, "seq": 1}
            return bytes([0x74, 0x20, 0x01, 0x02])  # max block length 258 bytes including the service and seq
        if sid == 0x36:
            if self.download is None:
                return bytes([NEGATIVE, sid, 0x24])  # requestSequenceError
            seq = req[1]
            if seq != self.download["seq"]:
                return bytes([NEGATIVE, sid, 0x73])  # wrongBlockSequenceCounter
            data = req[2:]
            d = self.download
            if d["received"] + len(data) > d["size"]:
                return bytes([NEGATIVE, sid, 0x13])
            self._flash_write(d["addr"] + d["received"], data)
            d["received"] += len(data)
            d["seq"] = (d["seq"] % 0xFF) + 1
            return bytes([0x76, seq])
        if sid == 0x37:
            if self.download is None or self.download["received"] != self.download["size"]:
                return bytes([NEGATIVE, sid, 0x24])
            self.download = None
            return bytes([0x77])
        if sid == 0x19:
            return self._handle_0x19(req)
        if sid == 0x14:
            group = int.from_bytes(req[1:4], "big")
            if group == 0xFFFFFF:
                self.dtcs.clear()
                self.freeze_frames.clear()
            elif group in self.dtcs:
                del self.dtcs[group]
                self.freeze_frames.pop(group, None)
            else:
                return bytes([NEGATIVE, sid, 0x31])
            return bytes([0x54])
        if sid == 0x11:
            if req[1] not in (0x01, 0x02, 0x03):
                return bytes([NEGATIVE, sid, 0x12])
            self._reset_pending = True  # the reset happens after the response is sent
            return bytes([0x51, req[1]])
        if sid == 0x22:
            did = (req[1] << 8) | req[2]
            if did not in self.dids:
                return bytes([NEGATIVE, sid, 0x31])
            return bytes([0x62, req[1], req[2]]) + self.dids[did]
        if sid == 0x27:
            sub = req[1]
            if sub == 0x01:
                return bytes([0x67, 0x01]) + self.seed.to_bytes(2, "big")
            if sub == 0x02:
                key = int.from_bytes(req[2:4], "big")
                if key == self.key_fn(self.seed):
                    self.unlocked = True
                    return bytes([0x67, 0x02])
                return bytes([NEGATIVE, sid, 0x35])
            return bytes([NEGATIVE, sid, 0x12])
        if sid == 0x2E:
            did = (req[1] << 8) | req[2]
            if not self.unlocked:
                return bytes([NEGATIVE, sid, 0x33])
            if did not in self.dids:
                return bytes([NEGATIVE, sid, 0x31])
            self.dids[did] = bytes(req[3:])
            return bytes([0x6E, req[1], req[2]])
        if sid == 0x31:
            sub, rid = req[1], (req[2] << 8) | req[3]
            if sub == 0x01:
                if rid not in self.routines:
                    return bytes([NEGATIVE, sid, 0x31])
                result = self.routines[rid]()
                self._routine_results[rid] = result
                return bytes([0x71, 0x01, req[2], req[3]]) + result
            if sub == 0x02:
                if rid not in self.routines:
                    return bytes([NEGATIVE, sid, 0x31])
                stop_fn = self.routine_stop_fn.get(rid)
                result = stop_fn() if stop_fn else b""
                return bytes([0x71, 0x02, req[2], req[3]]) + result
            if sub == 0x03:
                if rid not in self.routines:
                    return bytes([NEGATIVE, sid, 0x31])
                result = self._routine_results.get(rid, b"")
                return bytes([0x71, 0x03, req[2], req[3]]) + result
            return bytes([NEGATIVE, sid, 0x12])
        return bytes([NEGATIVE, sid, 0x11])

    def _handle_0x19(self, req: bytes) -> bytes:
        """ReadDTCInformation: subfunctions 0x01, 0x02, 0x04, 0x06, 0x0A, 0x0F, 0x17."""
        if len(req) < 2:
            return bytes([NEGATIVE, 0x19, 0x13])
        sub = req[1]

        if sub == 0x01:
            # ReportNumberOfDTCByStatusMask
            mask = req[2] if len(req) > 2 else 0xFF
            count = sum(1 for status in self.dtcs.values() if status & mask)
            return bytes([0x59, 0x01, 0xFF, 0x00, count >> 8, count & 0xFF])

        if sub == 0x02:
            # ReportDTCByStatusMask
            mask = req[2] if len(req) > 2 else 0xFF
            out = bytearray([0x59, 0x02, 0xFF])
            for code, status in self.dtcs.items():
                if status & mask:
                    out += code.to_bytes(3, "big") + bytes([status])
            return bytes(out)

        if sub == 0x04:
            # ReportDTCSnapshotRecordByDTCNumber (freeze frame)
            if len(req) < 5:
                return bytes([NEGATIVE, 0x19, 0x13])
            dtc_code = int.from_bytes(req[2:5], "big")
            record_num = req[5] if len(req) > 5 else 0xFF
            if dtc_code not in self.dtcs:
                return bytes([NEGATIVE, 0x19, 0x31])
            status = self.dtcs[dtc_code]
            out = bytearray([0x59, 0x04]) + dtc_code.to_bytes(3, "big") + bytes([status])
            # Gather matching freeze frame records
            ff_dtc = self.freeze_frames.get(dtc_code, {})
            records = ff_dtc.items() if record_num == 0xFF else (
                [(record_num, ff_dtc[record_num])] if record_num in ff_dtc else []
            )
            for rec_num, did_map in records:
                # Count how many DIDs fit
                did_entries = bytearray()
                for did_id, did_data in did_map.items():
                    did_entries += did_id.to_bytes(2, "big") + did_data
                out += bytes([rec_num, len(did_map)]) + did_entries
            return bytes(out)

        if sub == 0x06:
            # ReportDTCExtDataRecordByDTCNumber — returns empty ext data for known DTCs
            if len(req) < 5:
                return bytes([NEGATIVE, 0x19, 0x13])
            dtc_code = int.from_bytes(req[2:5], "big")
            if dtc_code not in self.dtcs:
                return bytes([NEGATIVE, 0x19, 0x31])
            status = self.dtcs[dtc_code]
            # Minimal response: DTC code + status + record number 0xFF + empty data
            ext_num = req[5] if len(req) > 5 else 0xFF
            return bytes([0x59, 0x06]) + dtc_code.to_bytes(3, "big") + bytes([status, ext_num])

        if sub == 0x0A:
            # ReportSupportedDTCs — all stored DTCs with status 0xFF mask
            out = bytearray([0x59, 0x0A, 0xFF])
            for code, status in self.dtcs.items():
                out += code.to_bytes(3, "big") + bytes([status])
            return bytes(out)

        if sub == 0x0F:
            # ReportFirstTestFailedDTC — first DTC with bit 0 set (testFailed)
            out = bytearray([0x59, 0x0F, 0xFF])
            for code, status in self.dtcs.items():
                if status & 0x01:
                    out += code.to_bytes(3, "big") + bytes([status])
                    break
            return bytes(out)

        if sub == 0x17:
            # ReportDTCWithPermanentStatus — DTCs with bit 5 set (permanentDTC)
            out = bytearray([0x59, 0x17, 0xFF])
            for code, status in self.dtcs.items():
                if status & 0x20:
                    out += code.to_bytes(3, "big") + bytes([status])
            return bytes(out)

        if sub == 0x09:
            # ReportSeverityInformationOfDTC — returns severity+functional_unit+status per DTC
            if len(req) < 5:
                return bytes([NEGATIVE, 0x19, 0x13])
            dtc_code = int.from_bytes(req[2:5], "big")
            if dtc_code not in self.dtcs:
                return bytes([NEGATIVE, 0x19, 0x31])
            status = self.dtcs[dtc_code]
            sev, func = self.severity.get(dtc_code, (0x20, 0x00))
            return bytes([0x59, 0x09, 0xFF]) + dtc_code.to_bytes(3, "big") + bytes([sev, func, status])

        return bytes([NEGATIVE, 0x19, 0x12])  # subFunctionNotSupported


class UdsClient:
    """Tester side: sends a UDS request over ISO-TP and returns the response payload."""

    def __init__(self, channel, req_id=0x7E0, resp_id=0x7E8, timeout=2.0):
        self.ep = IsoTpEndpoint(channel, tx_id=req_id, rx_id=resp_id, timeout=timeout)
        self.timeout = timeout

    def close(self):
        self.ep.close()

    def request(self, payload: bytes):
        self.ep.send(payload)
        end = time.time() + self.timeout
        while time.time() < end:
            resp = self.ep.recv(timeout=max(0.05, end - time.time()))
            if resp is None:
                break
            # skip 0x78 (response pending) and keep waiting for the final answer
            if resp[0] == NEGATIVE and resp[2] == 0x78:
                end = time.time() + self.timeout
                continue
            return resp
        raise TimeoutError("no UDS response")

    def expect_positive(self, payload: bytes):
        sid = payload[0]
        resp = self.request(payload)
        if resp[0] == NEGATIVE:
            raise AssertionError(f"UDS 0x{sid:02X} negative response: {NRC.get(resp[2], hex(resp[2]))}")
        if resp[0] != sid + 0x40:
            raise AssertionError(f"unexpected response SID 0x{resp[0]:02X} for 0x{sid:02X}")
        return resp
