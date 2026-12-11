"""Generic UART<->CAN bridge for a bare-metal vECU binary booted in QEMU, speaking a simple
ASCII "KEY:value KEY:value ...\\n" line protocol over its serial port (the same convention the
cruise-control Instrument Cluster and CruiseControl vECU binaries use).

This is the vVirtualTarget half of openSDV's sigNet/QEMU pairing: QEMU runs the real embedded
binary; this bridge is the wire between it and the rest of the (virtual or real) vehicle network
on a SocketCAN channel. It is deliberately DBC-driven and has no cruise-control-specific logic of
its own, so any vECU that speaks this line protocol can reuse it — this generalizes what
use_cases/cruise_control/10_simulation/ic_bridge.py did by hand for the Instrument Cluster alone.

Two independent directions, either or both may be configured:
  - `tx_fields`: real CAN bus signals -> UART lines sent TO the vECU (host acts as the vECU's
    "rest of bus" sender). `publish()` builds one line from the latest known value of each field.
  - `rx_fields`: UART lines the vECU itself emits -> real DBC-encoded CAN frames sent FROM the
    vECU onto the bus (the vECU acts as a real transmitting node). `pump_vecu_output()` runs this
    as a background thread.

A field is `(uart_key, message_name, signal_name)`. `connect()` blocks until the vECU's QEMU
chardev socket is listening (QEMU's `-chardev socket,...,server=on,wait=off` creates the file
immediately, but doesn't accept connections until the vECU's UART is initialized).
"""
import socket
import threading
import time

from opensdv.core import can_io
from opensdv.core.dbc import decode as dbc_decode
from opensdv.core.dbc import encode as dbc_encode


class VecuUartBridge:
    def __init__(self, socket_path, resolver, tx_fields=None, rx_fields=None, value_source=None,
                 formatters=None):
        """resolver: callable(message_name) -> DBC Message object (e.g. a loaded DbcStore's
        find_message, or a plain {name: Message} dict's .get).

        value_source: optional callable(message_name, signal_name, default=0.0) -> value, used by
        publish() instead of this bridge's own update_from_frame()-fed state. Pass an existing
        decoder shared by other nodes (e.g. multi_node_simulation.BusMirror.get) when one already
        exists on the bus, instead of running a second redundant RX loop just for this bridge.

        formatters: optional dict {uart_key: callable(value) -> str} for custom UART formatting.
        Without an entry the default is used: float→'{:.2f}', other→str(val)."""
        self.socket_path = socket_path
        self._resolver = resolver
        self.tx_fields = list(tx_fields or [])
        self.rx_fields = list(rx_fields or [])
        self._value_source = value_source
        self._formatters = dict(formatters or {})
        self._sock = None
        self._latest = {}  # (message_name, signal_name) -> value, fed by update_from_frame()
        self._rx_buf = ""
        self._pump_thread = None
        self._pump_stop = None
        self.frames_in = 0    # CAN frames absorbed into _latest via update_from_frame()
        self.frames_out = 0   # CAN frames the vECU itself caused to be transmitted
        self.lines_sent = 0   # UART lines sent to the vECU

    def connect(self, timeout_s=30.0):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        deadline = time.monotonic() + timeout_s
        while True:
            try:
                sock.connect(self.socket_path)
                self._sock = sock
                return
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() > deadline:
                    raise TimeoutError(
                        f"could not connect to {self.socket_path} — is QEMU running with "
                        f"-chardev socket,id=uart0,path={self.socket_path},server=on,wait=off ?"
                    )
                time.sleep(0.2)

    def update_from_frame(self, can_id, data):
        """Feed one real CAN frame (as delivered by a SocketCAN socket) into the bridge's
        knowledge of current signal values, for any configured tx_fields that reference it."""
        wanted_messages = {msg_name for _, msg_name, _ in self.tx_fields}
        for msg_name in wanted_messages:
            msg = self._resolver(msg_name)
            if msg is None or msg.id != can_id:
                continue
            values = dbc_decode(msg, data)
            for sig_name, val in values.items():
                self._latest[(msg_name, sig_name)] = val
            self.frames_in += 1

    def publish(self):
        """Send one UART line to the vECU built from the latest known tx_fields values.
        A field with no value seen yet is sent as 0. Returns the line sent (without newline)."""
        if self._sock is None:
            raise RuntimeError("not connected — call connect() first")
        parts = []
        for key, msg_name, sig_name in self.tx_fields:
            if self._value_source is not None:
                val = self._value_source(msg_name, sig_name, 0)
            else:
                val = self._latest.get((msg_name, sig_name), 0)
            fmt = self._formatters.get(key)
            if fmt is not None:
                formatted = fmt(val)
            elif isinstance(val, float):
                formatted = f"{val:.2f}"
            else:
                formatted = str(val)
            parts.append(f"{key}:{formatted}")
        line = " ".join(parts) + "\n"
        try:
            self._sock.sendall(line.encode())
            self.lines_sent += 1
        except (BrokenPipeError, OSError):
            return None
        return line.rstrip("\n")

    def _parse_vecu_line(self, line):
        """Parse one 'KEY:value KEY:value ...' line from the vECU into {key: str_value}."""
        out = {}
        for part in line.split():
            if ":" not in part:
                continue
            key, _, val = part.partition(":")
            out[key] = val
        return out

    def _encode_rx_frame(self, msg_name, fields_by_key):
        msg = self._resolver(msg_name)
        if msg is None:
            return None
        values = {}
        for key, m_name, sig_name in self.rx_fields:
            if m_name != msg_name or key not in fields_by_key:
                continue
            raw = fields_by_key[key]
            try:
                values[sig_name] = float(raw) if "." in raw else int(raw)
            except ValueError:
                continue
        if not values:
            return None
        return msg.id, dbc_encode(msg, values)

    def pump_vecu_output(self, bus_socket, poll_interval=0.05):
        """Background thread: read UART lines the vECU emits, decode rx_fields, and transmit the
        corresponding real CAN frame(s) on `bus_socket` (an already-open can_io socket). Returns
        immediately; call stop_pump() to end it."""
        if not self.rx_fields:
            raise RuntimeError("no rx_fields configured — nothing for pump_vecu_output to do")
        self._pump_stop = threading.Event()
        self._sock.settimeout(poll_interval)

        def _run():
            msg_names = {m for _, m, _ in self.rx_fields}
            while not self._pump_stop.is_set():
                try:
                    chunk = self._sock.recv(256)
                except socket.timeout:
                    continue
                except OSError:
                    return
                if not chunk:
                    return
                self._rx_buf += chunk.decode(errors="replace")
                while "\n" in self._rx_buf:
                    line, self._rx_buf = self._rx_buf.split("\n", 1)
                    fields = self._parse_vecu_line(line)
                    if not fields:
                        continue
                    for msg_name in msg_names:
                        result = self._encode_rx_frame(msg_name, fields)
                        if result is None:
                            continue
                        can_id, data = result
                        try:
                            bus_socket.send(can_io.encode(can_id, data))
                            self.frames_out += 1
                        except OSError:
                            pass

        self._pump_thread = threading.Thread(target=_run, daemon=True, name="vecu-uart-pump")
        self._pump_thread.start()

    def stop_pump(self):
        if self._pump_stop:
            self._pump_stop.set()
        if self._pump_thread:
            self._pump_thread.join(timeout=2.0)
            self._pump_thread = None

    def close(self):
        self.stop_pump()
        if self._sock:
            self._sock.close()
            self._sock = None
