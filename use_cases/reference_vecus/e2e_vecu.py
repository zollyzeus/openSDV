"""Reference vECU: AUTOSAR E2E Profile 2 cyclic CAN frame publisher.

Transmits a cyclic CAN frame on the named interface with an AUTOSAR E2E
Profile 2 counter + CRC appended to the payload.  Used in the cruise-control
use case to simulate a safety-relevant ECU whose frames are authenticated.

AUTOSAR E2E Profile 2 layout (8-byte classic CAN frame):
  Byte 0  : Counter (0–14, wraps to 0 after 14; 15 = invalid)
  Byte 1  : CRC-8 over [counter, data[0], data[1], …]  (Autosar CRC8)
  Bytes 2-7 : Application data (6 bytes)

Usage in a test::

    from use_cases.reference_vecus.e2e_vecu import E2EVecu
    vecu = E2EVecu(can_id=0x2A0, iface="vcan0", period_ms=10)
    vecu.start()
    # In another thread / test:
    vecu.set_data(bytes([0x01, 0x50, 0x00, 0x00, 0x00, 0x00]))  # speed=80 km/h
    # …
    vecu.stop()

The ``E2EReceiver`` helper validates received frames from a ``python-can``
BusABC or a captured frame list.
"""
import struct
import threading
import time
from typing import Optional


# ---------------------------------------------------------------------------
# AUTOSAR E2E Profile 2 CRC (CRC-8/SAE-J1850)
# ---------------------------------------------------------------------------

def _crc8_e2e_p2(data: bytes) -> int:
    """CRC-8 / SAE-J1850: poly 0x1D, init 0xFF, no reflect, final XOR 0xFF."""
    crc = 0xFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = (crc << 1) ^ 0x1D
            else:
                crc <<= 1
            crc &= 0xFF
    return crc ^ 0xFF


def e2e_p2_protect(data: bytes, counter: int) -> bytes:
    """Return an 8-byte E2E-protected frame from 6 bytes of application data."""
    if len(data) > 6:
        data = data[:6]
    data = data.ljust(6, b"\x00")
    counter_byte = counter & 0x0F  # 0–14; 15 = invalid
    protected = bytes([counter_byte]) + data
    crc = _crc8_e2e_p2(protected)
    return bytes([counter_byte, crc]) + data


def e2e_p2_check(frame: bytes) -> dict:
    """Validate an 8-byte E2E P2 frame. Returns {ok, counter, data, crc_error}."""
    if len(frame) < 8:
        return {"ok": False, "counter": None, "data": b"", "crc_error": True}
    counter = frame[0] & 0x0F
    received_crc = frame[1]
    app_data = frame[2:8]
    expected_crc = _crc8_e2e_p2(bytes([counter]) + app_data)
    crc_ok = (received_crc == expected_crc)
    invalid_counter = (counter == 0x0F)
    return {
        "ok": crc_ok and not invalid_counter,
        "counter": counter,
        "data": app_data,
        "crc_error": not crc_ok,
        "invalid_counter": invalid_counter,
    }


# ---------------------------------------------------------------------------
# E2E vECU publisher
# ---------------------------------------------------------------------------

class E2EVecu:
    """Cyclic CAN frame publisher with E2E Profile 2 protection.

    Parameters
    ----------
    can_id : int
        CAN message ID.
    iface : str
        SocketCAN interface (e.g. "vcan0" or "can0").
    period_ms : float
        Transmission period in milliseconds.
    """

    def __init__(self, can_id: int, iface: str = "vcan0", period_ms: float = 10.0):
        self._can_id = can_id
        self._iface = iface
        self._period_s = period_ms / 1000.0
        self._counter = 0
        self._data = bytes(6)
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._sock = None
        self._frames_sent = 0

    def set_data(self, data: bytes):
        """Update the 6-byte application payload (thread-safe)."""
        with self._lock:
            self._data = bytes(data[:6]).ljust(6, b"\x00")

    def start(self):
        """Open SocketCAN and start the transmission thread."""
        try:
            import socket as _sock
            # AF_CAN=29, SOCK_RAW=3, CAN_RAW=1
            self._sock = _sock.socket(29, 3, 1)
            self._sock.bind((self._iface,))
        except (OSError, AttributeError):
            self._sock = None
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="e2e-vecu")
        self._thread.start()

    def stop(self):
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass

    def stats(self) -> dict:
        return {"frames_sent": self._frames_sent, "counter": self._counter,
                "iface": self._iface, "can_id": f"0x{self._can_id:03X}"}

    def _run(self):
        _CAN_FRAME = struct.Struct("=IB3x8s")
        while not self._stop_evt.is_set():
            with self._lock:
                data = self._data
            frame_bytes = e2e_p2_protect(data, self._counter)
            self._counter = (self._counter + 1) % 15  # wrap 0–14; 15 = invalid

            if self._sock is not None:
                try:
                    can_frame = _CAN_FRAME.pack(self._can_id & 0x1FFFFFFF, 8,
                                                frame_bytes)
                    self._sock.send(can_frame)
                except OSError:
                    pass
            self._frames_sent += 1
            self._stop_evt.wait(self._period_s)


# ---------------------------------------------------------------------------
# E2E receiver / validator (for test assertions)
# ---------------------------------------------------------------------------

class E2EReceiver:
    """Validate a stream of E2E P2 frames.

    Call ``feed(raw_8_bytes)`` for each received frame; query ``errors`` and
    ``frames`` afterwards.
    """

    def __init__(self):
        self.frames: list = []
        self.errors: list = []
        self._last_counter: Optional[int] = None

    def feed(self, raw: bytes) -> dict:
        result = e2e_p2_check(raw)
        if not result["ok"]:
            self.errors.append(result)
        else:
            # Check for counter discontinuity (expected = last+1 mod 15)
            if self._last_counter is not None:
                expected = (self._last_counter + 1) % 15
                if result["counter"] != expected:
                    result["counter_jump"] = True
                    self.errors.append(result)
            self._last_counter = result["counter"]
            self.frames.append(result)
        return result

    def reset(self):
        self.frames.clear()
        self.errors.clear()
        self._last_counter = None
