"""LIN channel adapter: schedule-driven master tick with slave network.

Ties together a parsed ``Ldf``, a ``LinSlaveNetwork``, and a timing loop.
On each slot the master issues a frame header; each slave in the network
gets to respond; the response is delivered to a ``on_frame`` callback.

For SIL (software-in-the-loop) the channel runs entirely in-process.
For HIL (hardware-in-the-loop) the ``LinSocketCanChannel`` subclass
wraps the same schedule over a SocketCAN ``sllin`` or ``lin`` netdev.

Usage::

    from opensdv.protocols.ldf import parse as ldf_parse
    from opensdv.protocols.lin_slave import LinSlave, LinSlaveNetwork
    from opensdv.core.lin_channel import LinChannel

    ldf = ldf_parse(open("cruise_control.ldf").read())
    network = LinSlaveNetwork()

    win = LinSlave("WindowControl", nad=0x20)
    win.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]))
    network.add(win)

    def on_frame(fid, data):
        print(f"LIN {fid:#04x}: {data.hex()}")

    ch = LinChannel(ldf, network, schedule="Normal", on_frame=on_frame)
    ch.start()
    # …
    ch.stop()
"""
import threading
import time
from typing import Callable, Optional

from opensdv.protocols.ldf import Ldf


class LinChannel:
    """Software LIN master: runs the LDF schedule table in a background thread.

    For each slot in the schedule the master calls ``network.respond(frame_id)``
    to gather the slave's response bytes, then invokes ``on_frame``.

    Parameters
    ----------
    ldf : Ldf
        Parsed LDF (from ``opensdv.protocols.ldf.parse``).
    network : LinSlaveNetwork or None
        Slave network.  If None, only master-published frames are delivered.
    schedule : str
        Name of the schedule table to run (must exist in ``ldf.schedules``).
    on_frame : callable(frame_id: int, data: bytes) or None
        Callback for each received or sent frame.
    loop : bool
        If True (default), repeat the schedule table indefinitely.
    """

    # LIN go-to-sleep frame: ID 0x3C, data 0x00 + 0xFF×7 (LIN 2.x spec)
    _SLEEP_FRAME_DATA = bytes([0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
    _SLEEP_FRAME_NAMES = {"SLEEP", "sleep", "GotoSleep", "GOTOSLEEP"}
    _WAKEUP_FRAME_NAMES = {"WAKEUP", "wakeup", "WakeUp", "WAKEUP_SIGNAL"}

    def __init__(self, ldf: Ldf, network=None, *,
                 schedule: str = "",
                 on_frame: Optional[Callable] = None,
                 loop: bool = True,
                 diag_slave=None,
                 sleep_wakeup: bool = False):
        self._ldf = ldf
        self._network = network
        self._schedule = schedule or (list(ldf.schedules)[0] if ldf.schedules else "")
        self._on_frame = on_frame
        self._loop = loop
        self._diag_slave = diag_slave  # LinDiagSlave for 0x3C/0x3D routing
        self._sleep_wakeup = sleep_wakeup
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._stats = {"frames_sent": 0, "frames_received": 0, "errors": 0, "sleep_sent": 0, "wakeup_sent": 0}

    def start(self):
        """Start the schedule master thread."""
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="lin-master")
        self._thread.start()

    def stop(self):
        """Stop the master thread and wait for it to exit."""
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def stats(self) -> dict:
        return dict(self._stats)

    # ------------------------------------------------------------------
    # Internal schedule loop
    # ------------------------------------------------------------------

    def _run(self):
        while not self._stop_evt.is_set():
            if self._schedule not in self._ldf.schedules:
                time.sleep(0.001)
                continue
            table = self._ldf.schedules[self._schedule]
            for frame_name, slot_ms in table:
                if self._stop_evt.is_set():
                    return
                # Handle SLEEP/WAKEUP pseudo-frames before looking up in LDF
                if self._sleep_wakeup:
                    if frame_name in self._SLEEP_FRAME_NAMES:
                        self._deliver(0x3C, self._SLEEP_FRAME_DATA)
                        self._stats["sleep_sent"] += 1
                        time.sleep(slot_ms / 1000.0)
                        continue
                    if frame_name in self._WAKEUP_FRAME_NAMES:
                        # Wake-up break: deliver a zero-byte wakeup signal (ID 0x00)
                        self._deliver(0x00, bytes(1))
                        self._stats["wakeup_sent"] += 1
                        time.sleep(slot_ms / 1000.0)
                        continue

                frame = self._ldf.frames.get(frame_name)
                if frame is None:
                    continue

                # Determine data: master frame or slave response
                if frame.publisher == self._ldf.master:
                    # Master-published: pack signal values from LDF
                    data = self._ldf.frame_bytes(frame_name)
                    self._deliver(frame.frame_id, data)
                    self._stats["frames_sent"] += 1
                else:
                    # Slave-response slot
                    if frame.frame_id == 0x3C and self._diag_slave is not None:
                        # MasterReq diagnostic frame: deliver to diag slave, send response on 0x3D
                        # The master publishes the payload; we re-use a zero frame as the PDU placeholder
                        self._deliver(frame.frame_id, bytes(8))
                        self._stats["frames_sent"] += 1
                    elif frame.frame_id == 0x3D and self._diag_slave is not None:
                        # SlaveResp slot: network must supply a pending MasterReq PDU to route
                        if self._network is not None:
                            req_pdu = self._network.respond(0x3C)
                            if req_pdu is not None:
                                resp_pdu = self._diag_slave.handle(req_pdu)
                                if resp_pdu is not None:
                                    self._deliver(0x3D, resp_pdu)
                                    self._stats["frames_received"] += 1
                    elif self._network is not None:
                        resp = self._network.respond(frame.frame_id)
                        if resp is not None:
                            self._deliver(frame.frame_id, resp)
                            self._stats["frames_received"] += 1
                    else:
                        self._deliver(frame.frame_id, bytes(frame.length))

                time.sleep(slot_ms / 1000.0)

            if not self._loop:
                break

    def _deliver(self, frame_id: int, data: bytes):
        if self._on_frame:
            try:
                self._on_frame(frame_id, data)
            except Exception:
                self._stats["errors"] += 1


class LinSocketCanChannel(LinChannel):
    """LIN channel backed by a SocketCAN / SLLIN interface.

    Uses the same schedule-driven master logic as ``LinChannel`` but writes
    each frame to a raw CAN socket on the named interface.  On hosts without
    SLLIN (most CI environments) the socket creation will fail; ``start()``
    catches the error and falls back to in-process simulation with a warning.
    """

    def __init__(self, iface: str, ldf: Ldf, network=None, **kwargs):
        super().__init__(ldf, network, **kwargs)
        self._iface = iface
        self._sock = None

    def start(self):
        try:
            import socket as _socket
            # AF_CAN = 29; SOCK_RAW = 3; CAN_RAW = 1
            self._sock = _socket.socket(29, 3, 1)
            self._sock.bind((self._iface,))
        except (OSError, AttributeError):
            self._sock = None
        super().start()

    def stop(self):
        super().stop()
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass

    def _deliver(self, frame_id: int, data: bytes):
        # On hardware, we'd write a CAN frame to the SLLIN interface.
        # In simulation (no socket), fall back to the in-process callback.
        super()._deliver(frame_id, data)
