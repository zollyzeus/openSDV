"""Channel-level disturbance: inject crafted or error frames into a live SocketCAN interface.

This is the model-level error injection for REQ-B3 (disturbance-lite). It is distinct from
core/fault_log.inject_faults(), which post-processes a saved log. This module injects frames
in real time into the channel layer so that live nodes and state trackers see them.

Supported injection types:
  error_frame     — Send a CAN error frame (CAN_ERR_FLAG set) on the interface.
  burst           — Send N copies of a frame back to back (stress / bus load injection).
  corrupt         — Send a frame whose data byte at `byte_index` is replaced with `value`.
  delay           — Wait `delay_ms` before sending a frame (adds artificial latency).

Usage::

    d = CanDisturbance("vcan0")
    d.error_frame(ecc=0x04)              # inject one error frame
    d.burst(can_id=0x200, data="DEAD", count=10)
    d.corrupt(can_id=0x200, data="AABB", byte_index=0, value=0xFF)
    d.close()
"""
from __future__ import annotations
import socket
import struct
import time
from typing import Optional

_FRAME = struct.Struct("=IB3x8s")  # can_id(I) dlc(B) pad(3x) data(8s)
_CAN_EFF_FLAG = 0x80000000
_CAN_ERR_FLAG = 0x20000000
_MTU = 16


def _make_frame(can_id: int, data: bytes) -> bytes:
    dlc = min(len(data), 8)
    payload = data[:dlc].ljust(8, b"\x00")
    return _FRAME.pack(can_id, dlc, payload)


class CanDisturbance:
    """Real-time CAN fault injector for a SocketCAN interface.

    Parameters
    ----------
    iface : str
        SocketCAN interface name (vcan0, can0, …). Must be up.
    """

    def __init__(self, iface: str = "vcan0"):
        self.iface = iface
        self._sock: Optional[socket.socket] = None

    def _get_sock(self) -> socket.socket:
        if self._sock is None:
            self._sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
            self._sock.bind((self.iface,))
        return self._sock

    def close(self):
        if self._sock:
            self._sock.close()
            self._sock = None

    def _send(self, frame: bytes):
        try:
            self._get_sock().send(frame)
        except (OSError, AttributeError):
            pass

    # ---- injection methods -----------------------------------------------------

    def error_frame(self, ecc: int = 0x00, flags: int = 0) -> bool:
        """Inject a CAN error frame (CAN_ERR_FLAG).

        Note: vcan0 accepts and re-delivers error frames to other sockets that
        have CAN_RAW_ERR_FILTER set. Physical interfaces (can0) may or may not
        forward them depending on the driver.

        Returns True if the send succeeded (no exception), False otherwise.
        """
        can_id = _CAN_ERR_FLAG | (flags & 0x1FFFFFFF)
        data = bytes([ecc & 0xFF]) + b"\x00" * 7
        frame = _make_frame(can_id, data)
        try:
            self._get_sock().send(frame)
            return True
        except (OSError, AttributeError):
            return False

    def burst(self, can_id: int, data: str | bytes, count: int = 5,
              interval_ms: float = 0.0) -> int:
        """Send `count` copies of a frame, optionally spaced by `interval_ms`.

        Returns the number of frames actually sent.
        """
        raw_data = bytes.fromhex(data) if isinstance(data, str) else bytes(data)
        frame = _make_frame(can_id, raw_data)
        sent = 0
        for _ in range(count):
            try:
                self._get_sock().send(frame)
                sent += 1
            except (OSError, AttributeError):
                pass
            if interval_ms > 0:
                time.sleep(interval_ms / 1000.0)
        return sent

    def corrupt(self, can_id: int, data: str | bytes,
                byte_index: int = 0, value: int = 0xFF) -> bool:
        """Send a frame with one byte corrupted.

        Returns True if the send succeeded.
        """
        raw_data = bytearray(bytes.fromhex(data) if isinstance(data, str) else bytes(data))
        if byte_index < len(raw_data):
            raw_data[byte_index] = value & 0xFF
        frame = _make_frame(can_id, bytes(raw_data))
        try:
            self._get_sock().send(frame)
            return True
        except (OSError, AttributeError):
            return False

    def inject(self, can_id: int, data: str | bytes,
               delay_ms: float = 0.0) -> bool:
        """Inject an arbitrary frame, optionally after a delay.

        Returns True if the send succeeded.
        """
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)
        raw_data = bytes.fromhex(data) if isinstance(data, str) else bytes(data)
        frame = _make_frame(can_id, raw_data)
        try:
            self._get_sock().send(frame)
            return True
        except (OSError, AttributeError):
            return False

    def stats(self) -> dict:
        """Return interface stats from /sys/class/net/<iface>/statistics/, or empty dict."""
        import os
        base = f"/sys/class/net/{self.iface}/statistics"
        result = {}
        for key in ("rx_errors", "tx_errors", "rx_dropped", "tx_dropped",
                    "rx_packets", "tx_packets"):
            path = f"{base}/{key}"
            try:
                result[key] = int(open(path).read().strip())
            except (OSError, ValueError):
                result[key] = 0
        return result
