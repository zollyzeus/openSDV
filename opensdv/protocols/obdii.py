"""OBD-II (SAE J1979 / ISO 15031-5) over ISO 15765-4 CAN, on the ISO-TP stack.

Implemented: Mode 01 (current data, PIDs in PIDS table), Mode 03 (stored DTCs), Mode 04 (clear DTCs), and
functional addressing (0x7DF broadcast).  Mode 01 PID 0x00 (supported-PID bitmap for 01-20) is answered from
the configured PIDs.
Not implemented: Mode 02 (freeze frame), Modes 05-0A, multi-bank O2 sensors, the 0x21-0x4E PID range, and
per-PID availability timing.

Physical addressing: request 0x7E0 + n, response 0x7E8 + n. Functional addressing: request 0x7DF, response from
each ECU on its physical response address. Each PID value is stored as its raw data bytes encoded from an
engineering value with the J1979 formula, so set/get round-trips are exact to the PID's resolution.
"""
import threading
import time

from opensdv.protocols.isotp import IsoTpEndpoint

MODE_CURRENT = 0x01
MODE_DTC = 0x03
MODE_CLEAR_DTC = 0x04
POSITIVE = 0x40
NEGATIVE = 0x7F
NRC_SERVICE_NOT_SUPPORTED = 0x11
NRC_SUBFUNCTION_NOT_SUPPORTED = 0x12
FUNCTIONAL_ADDR = 0x7DF


def _u16(b):
    return (b[0] << 8) | b[1]


def _percent(raw):   # A*100/255
    return raw[0] * 100 / 255


# name, unit, data bytes, decode(raw bytes) -> value, encode(value) -> raw bytes
PIDS = {
    0x04: {"name": "Calculated engine load", "unit": "%", "n": 1,
           "decode": _percent, "encode": lambda v: bytes([_clamp(round(v * 255 / 100), 0, 255)])},
    0x05: {"name": "Engine coolant temperature", "unit": "degC", "n": 1,
           "decode": lambda b: b[0] - 40, "encode": lambda v: bytes([_clamp(round(v + 40), 0, 255)])},
    0x0A: {"name": "Fuel pressure", "unit": "kPa", "n": 1,
           "decode": lambda b: b[0] * 3, "encode": lambda v: bytes([_clamp(round(v / 3), 0, 255)])},
    0x0B: {"name": "Intake manifold absolute pressure", "unit": "kPa", "n": 1,
           "decode": lambda b: b[0], "encode": lambda v: bytes([_clamp(round(v), 0, 255)])},
    0x0C: {"name": "Engine RPM", "unit": "rpm", "n": 2,
           "decode": lambda b: _u16(b) / 4, "encode": lambda v: _clamp(round(v * 4), 0, 0xFFFF).to_bytes(2, "big")},
    0x0D: {"name": "Vehicle speed", "unit": "km/h", "n": 1,
           "decode": lambda b: b[0], "encode": lambda v: bytes([_clamp(round(v), 0, 255)])},
    0x0E: {"name": "Timing advance", "unit": "deg BTDC", "n": 1,
           "decode": lambda b: b[0] / 2 - 64, "encode": lambda v: bytes([_clamp(round((v + 64) * 2), 0, 255)])},
    0x0F: {"name": "Intake air temperature", "unit": "degC", "n": 1,
           "decode": lambda b: b[0] - 40, "encode": lambda v: bytes([_clamp(round(v + 40), 0, 255)])},
    0x10: {"name": "MAF air flow rate", "unit": "g/s", "n": 2,
           "decode": lambda b: _u16(b) / 100, "encode": lambda v: _clamp(round(v * 100), 0, 0xFFFF).to_bytes(2, "big")},
    0x11: {"name": "Throttle position", "unit": "%", "n": 1,
           "decode": _percent, "encode": lambda v: bytes([_clamp(round(v * 255 / 100), 0, 255)])},
    0x2F: {"name": "Fuel tank level input", "unit": "%", "n": 1,
           "decode": _percent, "encode": lambda v: bytes([_clamp(round(v * 255 / 100), 0, 255)])},
}


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(v)))


def decode_pid(pid, data):
    """Decode a Mode 01 PID's data bytes to (engineering value, unit)."""
    spec = PIDS[pid]
    if len(data) != spec["n"]:
        raise ValueError(f"PID 0x{pid:02X} expects {spec['n']} data byte(s), got {len(data)}")
    return spec["decode"](data), spec["unit"]


def encode_pid(pid, value):
    """Encode an engineering value to the PID's raw data bytes (clamped to the PID's range)."""
    if pid not in PIDS:
        raise ValueError(f"PID 0x{pid:02X} is not supported")
    return PIDS[pid]["encode"](float(value))


def supported_bitmap(pids, base=0x00):
    """Mode 01 PID 0x00/0x20/... supported-PID bitmap: 4 bytes covering base+1 .. base+32."""
    bits = 0
    for pid in pids:
        if base < pid <= base + 0x20 and pid != base:
            bits |= 1 << (0x20 - (pid - base))
    return bits.to_bytes(4, "big")


class ObdServer:
    """Simulated OBD-II ECU. Answers Mode 01/03/04 requests on req_id (and optionally func_id) with
    responses on resp_id."""

    def __init__(self, channel, req_id=0x7E0, resp_id=0x7E8, values=None, func_id=FUNCTIONAL_ADDR):
        self.channel = channel
        self.req_id, self.resp_id = req_id, resp_id
        self.func_id = func_id    # also listen for broadcast OBD-II requests (0x7DF); None to disable
        self.values = {}          # pid -> raw data bytes
        self.dtcs = []            # list of 2-byte DTC codes (ints)
        self.requests = 0
        self._lock = threading.Lock()
        self._ep = None
        self._func_ep = None
        self._thread = None
        self._running = False
        for pid, value in (values or {}).items():
            self.set_value(pid, value)

    def set_value(self, pid, value):
        """Set the current value of a Mode 01 PID, in engineering units. Unsupported PIDs raise ValueError."""
        raw = encode_pid(int(pid), value)
        with self._lock:
            self.values[int(pid)] = raw

    def get_raw(self, pid):
        with self._lock:
            return self.values.get(pid)

    def set_dtc(self, code):
        """Inject a stored DTC. code is a 2-byte integer (e.g. 0x0123 for P0123)."""
        with self._lock:
            code = int(code) & 0xFFFF
            if code not in self.dtcs:
                self.dtcs.append(code)

    def clear_dtcs(self):
        """Clear all stored DTCs (Mode 04 effect)."""
        with self._lock:
            self.dtcs.clear()

    def start(self):
        self._ep = IsoTpEndpoint(self.channel, tx_id=self.resp_id, rx_id=self.req_id, timeout=2.0)
        if self.func_id is not None:
            self._func_ep = IsoTpEndpoint(self.channel, tx_id=self.resp_id, rx_id=self.func_id, timeout=2.0)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="obd-server")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        for ep in (self._ep, self._func_ep):
            if ep:
                ep.close()
        self._ep = self._func_ep = None

    def _loop(self):
        endpoints = [self._ep] + ([self._func_ep] if self._func_ep else [])
        while self._running:
            for ep in endpoints:
                try:
                    req = ep.recv(timeout=0.1)
                except Exception:
                    req = None
                if req:
                    self.requests += 1
                    ep.send(self.handle(req))

    def handle(self, req: bytes) -> bytes:
        if not req:
            return bytes([NEGATIVE, 0, NRC_SERVICE_NOT_SUPPORTED])
        mode = req[0]
        if mode == MODE_CURRENT:
            if len(req) < 2:
                return bytes([NEGATIVE, mode, NRC_SERVICE_NOT_SUPPORTED])
            pid = req[1]
            if pid == 0x00:
                with self._lock:
                    present = list(self.values)
                return bytes([POSITIVE | MODE_CURRENT, 0x00]) + supported_bitmap(present, base=0x00)
            with self._lock:
                raw = self.values.get(pid)
            if raw is None:
                return bytes([NEGATIVE, MODE_CURRENT, NRC_SUBFUNCTION_NOT_SUPPORTED])
            return bytes([POSITIVE | MODE_CURRENT, pid]) + raw
        if mode == MODE_DTC:
            with self._lock:
                dtcs = list(self.dtcs)
            payload = bytes([POSITIVE | MODE_DTC, len(dtcs)])
            for code in dtcs:
                payload += code.to_bytes(2, "big")
            return payload
        if mode == MODE_CLEAR_DTC:
            self.clear_dtcs()
            return bytes([POSITIVE | MODE_CLEAR_DTC])
        return bytes([NEGATIVE, mode, NRC_SERVICE_NOT_SUPPORTED])


class ObdClient:
    """Tester side: requests Mode 01/03/04 over ISO-TP. req_id=0x7DF uses functional (broadcast) addressing."""

    def __init__(self, channel, req_id=0x7E0, resp_id=0x7E8, timeout=2.0):
        self.ep = IsoTpEndpoint(channel, tx_id=req_id, rx_id=resp_id, timeout=timeout)
        self.timeout = timeout

    def close(self):
        self.ep.close()

    def request_raw(self, pid):
        self.ep.send(bytes([MODE_CURRENT, pid]))
        end = time.time() + self.timeout
        while time.time() < end:
            resp = self.ep.recv(timeout=max(0.05, end - time.time()))
            if resp is None:
                break
            if resp[0] == NEGATIVE:
                raise ValueError(f"OBD negative response 0x{resp[2]:02X} for PID 0x{pid:02X}")
            if resp[0] == POSITIVE | MODE_CURRENT and resp[1] == pid:
                return resp[2:]
        raise TimeoutError(f"no OBD response for PID 0x{pid:02X}")

    def request(self, pid):
        raw = self.request_raw(pid)
        value, unit = decode_pid(pid, raw)
        return value, unit, raw

    def read_dtcs(self):
        """Mode 03: returns list of DTC codes (ints)."""
        self.ep.send(bytes([MODE_DTC]))
        end = time.time() + self.timeout
        while time.time() < end:
            resp = self.ep.recv(timeout=max(0.05, end - time.time()))
            if resp is None:
                break
            if resp[0] == NEGATIVE:
                raise ValueError(f"OBD negative response 0x{resp[2]:02X} for Mode 03")
            if resp[0] == POSITIVE | MODE_DTC:
                count = resp[1]
                codes = []
                for i in range(count):
                    offset = 2 + i * 2
                    codes.append((resp[offset] << 8) | resp[offset + 1])
                return codes
        raise TimeoutError("no OBD response for Mode 03")

    def clear_dtcs(self):
        """Mode 04: clear all stored DTCs."""
        self.ep.send(bytes([MODE_CLEAR_DTC]))
        end = time.time() + self.timeout
        while time.time() < end:
            resp = self.ep.recv(timeout=max(0.05, end - time.time()))
            if resp is None:
                break
            if resp[0] == NEGATIVE:
                raise ValueError(f"OBD negative response 0x{resp[2]:02X} for Mode 04")
            if resp[0] == POSITIVE | MODE_CLEAR_DTC:
                return
        raise TimeoutError("no OBD response for Mode 04")
