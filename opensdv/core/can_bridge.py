"""Python-level CAN bridge: bidirectional frame relay between two SocketCAN interfaces.

This is the userspace fallback when cangw is not available. For production use,
prefer `cangw` (kernel-level, zero-copy) via CanBridgeConfig in hardware/can_config.py.

The bridge runs two threads (one per direction) and relays CAN frames.
Classic CAN only on each direction; FD frames are truncated to 8 bytes if the
destination MTU is 16 (classic-only interface such as can0 on Kvaser Leaf Light v2).

Usage::

    bridge = CanBridge("vcan0", "can0", truncate_fd=True)
    bridge.start()
    # ... frames flow in both directions
    bridge.stop()
    stats = bridge.stats()      # {fwd_count, rev_count, errors}
"""
from __future__ import annotations
import socket
import struct
import threading
import time
from typing import Optional

_FRAME = struct.Struct("=IB3x8s")   # classic CAN: can_id(I), dlc(B), pad(3s), data(8s)
_FRAME_SIZE = _FRAME.size           # 16 bytes
CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000


class CanBridge:
    """Userspace bidirectional CAN bridge between two SocketCAN interfaces.

    Parameters
    ----------
    source : str
        First SocketCAN interface name (e.g. "vcan0").
    dest : str
        Second SocketCAN interface name (e.g. "can0").
    bidirectional : bool
        If True, relay in both directions. If False, source → dest only.
    truncate_fd : bool
        If True, truncate FD frames (> 8 bytes) to 8 bytes for classic-only destinations.
    filter_id : int or None
        Only relay this CAN ID. None relays all frames.
    filter_mask : int
        Mask for filter_id comparison.
    """

    def __init__(self, source: str, dest: str, bidirectional: bool = True,
                 truncate_fd: bool = True, filter_id: Optional[int] = None,
                 filter_mask: int = 0x7FF):
        self.source = source
        self.dest = dest
        self.bidirectional = bidirectional
        self.truncate_fd = truncate_fd
        self.filter_id = filter_id
        self.filter_mask = filter_mask

        self._fwd_count = 0
        self._rev_count = 0
        self._errors = 0
        self._running = False
        self._threads: list = []
        self._lock = threading.Lock()

    def start(self):
        """Open sockets and start forwarding threads."""
        self._running = True
        # Forward: source → dest
        t = threading.Thread(target=self._relay_loop,
                             args=(self.source, self.dest, "fwd"), daemon=True)
        t.start()
        self._threads.append(t)
        # Reverse: dest → source
        if self.bidirectional:
            t = threading.Thread(target=self._relay_loop,
                                 args=(self.dest, self.source, "rev"), daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self):
        """Stop the bridge threads."""
        self._running = False
        for t in self._threads:
            t.join(timeout=2.0)
        self._threads.clear()

    def stats(self) -> dict:
        with self._lock:
            return {
                "fwd_count": self._fwd_count,
                "rev_count": self._rev_count,
                "errors": self._errors,
                "source": self.source,
                "dest": self.dest,
            }

    def _relay_loop(self, src_if: str, dst_if: str, direction: str):
        try:
            rx_sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
            tx_sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
            rx_sock.settimeout(0.1)
            rx_sock.bind((src_if,))
            tx_sock.bind((dst_if,))
        except (OSError, AttributeError):
            # PF_CAN not available (not Linux, or interface down) — exit silently
            return

        try:
            while self._running:
                try:
                    frame = rx_sock.recv(_FRAME_SIZE)
                except socket.timeout:
                    continue
                except OSError:
                    break

                if len(frame) < _FRAME_SIZE:
                    continue

                can_id, dlc, data = _FRAME.unpack(frame[:_FRAME_SIZE])
                raw_id = can_id & ~(CAN_EFF_FLAG | CAN_RTR_FLAG | CAN_ERR_FLAG)

                # Apply ID filter
                if self.filter_id is not None:
                    if (raw_id & self.filter_mask) != (self.filter_id & self.filter_mask):
                        continue

                payload = data[:dlc]
                if self.truncate_fd and dlc > 8:
                    payload = payload[:8]
                    dlc = 8

                out = _FRAME.pack(can_id, dlc, payload.ljust(8, b"\x00"))
                try:
                    tx_sock.send(out)
                    with self._lock:
                        if direction == "fwd":
                            self._fwd_count += 1
                        else:
                            self._rev_count += 1
                except OSError:
                    with self._lock:
                        self._errors += 1
        finally:
            rx_sock.close()
            tx_sock.close()


class CanBridgeStats:
    """Lightweight stats-only wrapper — same interface as CanBridge but never opens sockets."""

    def __init__(self, source: str, dest: str):
        self.source = source
        self.dest = dest
        self._counts = {"fwd": 0, "rev": 0, "errors": 0}

    def record(self, direction: str = "fwd", error: bool = False):
        if error:
            self._counts["errors"] += 1
        else:
            self._counts[direction] = self._counts.get(direction, 0) + 1

    def stats(self) -> dict:
        return {"fwd_count": self._counts["fwd"], "rev_count": self._counts["rev"],
                "errors": self._counts["errors"], "source": self.source, "dest": self.dest}
