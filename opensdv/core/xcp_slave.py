"""
xcp_slave.py — Minimal XCP-on-UDP slave for openSDV workbench.

Implements the XCP Basic command set sufficient for DAQ measurement
and parameter calibration (CANape-equivalent):
  CONNECT, DISCONNECT, GET_STATUS, GET_COMM_MODE_INFO,
  SHORT_UPLOAD (read), SHORT_DOWNLOAD (write / calibrate),
  SET_MTA, GET_ID.

The slave exposes a shared `_MEM` bytearray as addressable memory.
Write to it from the UART/CAN threads; the workbench tab reads it
via XCP DAQ polling.

Usage (embedded):
    from opensdv.core.xcp_slave import XcpSlave
    slave = XcpSlave(port=17000)
    slave.start()
    slave.write_signal("VehicleSpeed", 80.0)
    slave.write_signal("CC_State", 1.0)
"""
from __future__ import annotations
import socket
import struct
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

# ── Memory map (256 bytes, word-addressed) ──────────────────────────────────
_MEM_SIZE = 256
_MEM = bytearray(_MEM_SIZE)
_MEM_LOCK = threading.Lock()

# Signal name → (byte_offset, fmt)  fmt is struct format char
SIGNAL_MAP: dict[str, tuple[int, str]] = {
    "VehicleSpeed":  (0,  "f"),   # 4 bytes float
    "ActualSpeed":   (4,  "f"),
    "CC_State":      (8,  "B"),   # 1 byte uint8
    "CC_SetSpeed":   (9,  "f"),
    "CCActive":      (13, "B"),
    "BrakePedal":    (14, "B"),
}

# ── DAQ list support ────────────────────────────────────────────────────────
_DAQ_MAX_LISTS = 4
_DAQ_MAX_ODTS  = 8

@dataclass
class _OdtEntry:
    addr: int = 0
    size: int = 1
    ext:  int = 0

@dataclass
class _DaqList:
    mode:          int  = 0
    prescaler:     int  = 1
    entries:       list = field(default_factory=list)
    event_channel: int  = 0
    rate_ms:       int  = 100

_DAQ_LISTS: list = [_DaqList() for _ in range(_DAQ_MAX_LISTS)]
_DAQ_PTR_LIST = 0
_DAQ_PTR_ODT  = 0

# XCP command bytes
_CMD_CONNECT       = 0xFF
_CMD_DISCONNECT    = 0xFE
_CMD_GET_STATUS    = 0xFD
_CMD_GET_COMM_MODE = 0xFB
_CMD_SHORT_UPLOAD  = 0xF4
_CMD_SHORT_DOWNLOAD = 0xED
_CMD_SET_MTA       = 0xF6
_CMD_GET_ID        = 0xFA

_RESP_OK  = 0xFF
_RESP_ERR = 0xFE

_SLAVE_INSTANCE: Optional["XcpSlave"] = None


def _ok(*payload: int) -> bytes:
    return bytes([_RESP_OK] + list(payload))

def _err(code: int) -> bytes:
    return bytes([_RESP_ERR, 0x00, 0x00, code])


class XcpSlave:
    def __init__(self, port: int = 17000, host: str = "127.0.0.1"):
        self._port = port
        self._host = host
        self._sock: Optional[socket.socket] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._mta = 0
        self._last_addr: Optional[tuple] = None

    def start(self) -> None:
        global _SLAVE_INSTANCE
        self._running = True
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self._host, self._port))
        self._sock.settimeout(1.0)
        self._thread = threading.Thread(target=self._serve, daemon=True, name="xcp-slave")
        self._thread.start()
        _SLAVE_INSTANCE = self

    def stop(self) -> None:
        global _SLAVE_INSTANCE
        self._running = False
        if self._sock:
            self._sock.close()
        _SLAVE_INSTANCE = None

    def write_signal(self, name: str, value: float) -> None:
        if name not in SIGNAL_MAP:
            return
        offset, fmt = SIGNAL_MAP[name]
        raw = struct.pack(fmt, int(value) if fmt == "B" else value)
        with _MEM_LOCK:
            _MEM[offset:offset + len(raw)] = raw

    def _serve(self) -> None:
        assert self._sock
        while self._running:
            try:
                data, addr = self._sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                continue
            self._last_addr = addr
            resp = self._handle(data)
            if resp:
                try:
                    self._sock.sendto(resp, addr)
                except OSError:
                    pass

    def _handle(self, data: bytes) -> Optional[bytes]:
        if not data:
            return None
        cmd = data[0]

        if cmd == _CMD_CONNECT:
            return _ok(0x00, 0x00, 0x01, 0x01, 0xFF, 0x00, 0x01, 0x00)

        if cmd == _CMD_DISCONNECT:
            return _ok()

        if cmd == _CMD_GET_STATUS:
            return _ok(0x00, 0x00, 0x00, 0x00, 0x00, 0x00)

        if cmd == _CMD_GET_COMM_MODE:
            return _ok(0x00, 0x00, 0x00, 0x01, 0x00, 0x08, 0x08, 0x00)

        if cmd == _CMD_GET_ID:
            name = b"openSDV_XCP_Slave"
            return _ok(0x00, 0x00, 0x00, len(name)) + name

        if cmd == _CMD_SET_MTA:
            if len(data) >= 8:
                self._mta = struct.unpack_from("<I", data, 4)[0]
            return _ok()

        if cmd == _CMD_SHORT_UPLOAD:
            if len(data) < 8:
                return _err(0x20)
            n = data[1]
            addr = struct.unpack_from("<I", data, 4)[0]
            if addr + n > _MEM_SIZE:
                return _err(0x22)
            with _MEM_LOCK:
                payload = bytes(_MEM[addr:addr + n])
            return _ok(*payload)

        if cmd == _CMD_SHORT_DOWNLOAD:
            if len(data) < 9:
                return _err(0x20)
            n = data[1]
            addr = struct.unpack_from("<I", data, 4)[0]
            value_bytes = data[8:8 + n]
            if addr + n > _MEM_SIZE:
                return _err(0x22)
            with _MEM_LOCK:
                _MEM[addr:addr + n] = value_bytes
            return _ok()

        # ── DAQ list commands ────────────────────────────────────────
        global _DAQ_PTR_LIST, _DAQ_PTR_ODT

        if cmd == 0xE3:  # CLEAR_DAQ_LIST
            daq_num = data[2] if len(data) > 2 else 0
            if daq_num < _DAQ_MAX_LISTS:
                _DAQ_LISTS[daq_num].entries.clear()
                _DAQ_LISTS[daq_num].mode = 0
            return _ok()

        if cmd == 0xE2:  # SET_DAQ_PTR
            if len(data) >= 4:
                _DAQ_PTR_LIST = data[2]; _DAQ_PTR_ODT = data[3]
            return _ok()

        if cmd == 0xE1:  # WRITE_DAQ  data[2]=size, data[3]=ext, data[4:8]=addr
            if len(data) >= 8 and _DAQ_PTR_LIST < _DAQ_MAX_LISTS:
                entry = _OdtEntry(
                    addr=struct.unpack_from("<I", data, 4)[0],
                    size=data[2], ext=data[3],
                )
                dl = _DAQ_LISTS[_DAQ_PTR_LIST]
                while len(dl.entries) <= _DAQ_PTR_ODT:
                    dl.entries.append(_OdtEntry())
                dl.entries[_DAQ_PTR_ODT] = entry
            return _ok()

        if cmd == 0xE0:  # SET_DAQ_LIST_MODE
            if len(data) >= 5:
                daq_num = data[2]
                if daq_num < _DAQ_MAX_LISTS:
                    _DAQ_LISTS[daq_num].prescaler = max(1, data[4])
                    _DAQ_LISTS[daq_num].event_channel = data[3]
            return _ok()

        if cmd == 0xDE:  # START_STOP_DAQ_LIST  data[1]=mode, data[2]=daq_num
            if len(data) >= 3:
                mode = data[1]; daq_num = data[2]
                if daq_num < _DAQ_MAX_LISTS:
                    _DAQ_LISTS[daq_num].mode = 1 if mode == 1 else 0
            return _ok(0x00, 0x00)

        if cmd == 0xDD:  # START_STOP_SYNCH  data[1]: 0=stop all, 1=start armed
            if len(data) >= 2:
                if data[1] == 0:
                    for dl in _DAQ_LISTS: dl.mode = 0
                elif data[1] == 1:
                    for dl in _DAQ_LISTS:
                        if dl.mode == 1 and dl.entries:
                            self._start_daq_thread(dl)
            return _ok()

        return _err(0x20)

    def _start_daq_thread(self, dl: _DaqList) -> None:
        t = threading.Thread(target=self._daq_worker, args=(dl,), daemon=True)
        t.start()

    def _daq_worker(self, dl: _DaqList) -> None:
        rate = max(10, dl.rate_ms) / 1000.0
        while self._running and dl.mode == 1:
            payload = bytearray([0xFD, 0x00])
            with _MEM_LOCK:
                for entry in dl.entries:
                    a, s = entry.addr, entry.size
                    if 0 <= a < _MEM_SIZE and a + s <= _MEM_SIZE:
                        payload.extend(_MEM[a:a + s])
            if self._sock and self._last_addr:
                try: self._sock.sendto(bytes(payload), self._last_addr)
                except OSError: pass
            time.sleep(rate)
