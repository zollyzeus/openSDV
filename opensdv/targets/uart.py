"""UART bridge: reads a target's serial console over TCP, keeps the recent lines, and can write
bytes back the other way (`send`), landing in the target's UART receive register exactly as an
external device on the RX pin would. Renode's `CreateServerSocketTerminal` is a real bidirectional
terminal socket; earlier versions of this bridge only ever read from it, so there was no way to
stimulate a vECU over UART the way ADC, DIO, SPI and I2C already support a `drive`-style input.

The read side is a dedicated thread blocking on `recv`, the right model for a byte stream (the
RTOS equivalent is an interrupt handler, not a polling loop: you don't poll for the next byte,
you react when it arrives). What the real-time tick (opensdv.core.rtsched) adds is a periodic,
non-blocking task that turns the byte/line counters the reader thread keeps into a rate, so UART
throughput is visible the same way CAN tick tasks are: by polling `stats()`, not by guessing.
"""
import socket
import threading
import time
from collections import deque

import opensdv.core.events as events
from opensdv.core.rtsched import rt

STATS_PERIOD_MS = 200


class UartBridge:
    def __init__(self, ecu_id, port, maxlen=2000):
        self.ecu_id = ecu_id
        self.port = port
        self.lines = deque(maxlen=maxlen)
        self._partial = ""
        self._running = False
        self._sock = None
        self._thread = None
        self._byte_count = 0
        self._line_count = 0
        self._last_line_at = None
        self._stats_prev = (0, 0, time.perf_counter())
        self.stats = {"bytes_per_s": 0.0, "lines_per_s": 0.0, "last_line_age_s": None}
        self._stats_task = f"uart-stats:{ecu_id}"

    def start(self, connect_timeout=30):
        self._running = True
        self._thread = threading.Thread(target=self._run, args=(connect_timeout,), daemon=True,
                                        name=f"uart-{self.ecu_id}")
        self._thread.start()
        rt.register(self._stats_task, STATS_PERIOD_MS, self._update_stats)

    def wait_connected(self, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            if self._sock is not None:
                return True
            if self._thread is None or not self._thread.is_alive():
                return False
            time.sleep(0.05)
        return False

    def send(self, data: bytes):
        """Write bytes into the target's UART receive register, as an external device on the RX
        pin would. The socket is the same bidirectional terminal connection the reader thread
        reads from; sending and receiving on it from different threads is safe (separate OS-level
        buffers per direction)."""
        sock = self._sock
        if sock is None:
            raise RuntimeError("UART is not connected")
        sock.sendall(data)

    def stop(self):
        self._running = False
        rt.unregister(self._stats_task)
        if self._sock:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._sock.close()
        if self._thread:
            self._thread.join(timeout=2)

    def _connect(self, timeout):
        deadline = time.time() + timeout
        while self._running and time.time() < deadline:
            try:
                return socket.create_connection(("127.0.0.1", self.port), timeout=1)
            except OSError:
                time.sleep(0.2)
        return None

    def _run(self, connect_timeout):
        self._sock = self._connect(connect_timeout)
        if self._sock is None:
            self._append(f"[uart] could not connect to 127.0.0.1:{self.port}\n")
            return
        self._sock.settimeout(0.5)
        while self._running:
            try:
                data = self._sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            self._append(data.decode("utf-8", errors="replace").replace("\r", ""))

    def _append(self, text):
        self._byte_count += len(text.encode("utf-8", errors="replace"))
        text = self._partial + text
        *complete, self._partial = text.split("\n")
        for line in complete:
            entry = {"time": time.time(), "text": line, "ecu": self.ecu_id}
            self.lines.append(entry)
            self._line_count += 1
            self._last_line_at = entry["time"]
            events.emit("uart", entry)

    def _update_stats(self):
        """Tick task: turn the running byte/line counters into a rate. Pure arithmetic over
        counters the reader thread already maintains, so this never blocks."""
        prev_bytes, prev_lines, prev_t = self._stats_prev
        now = time.perf_counter()
        dt = now - prev_t
        if dt <= 0:
            return
        self.stats["bytes_per_s"] = round((self._byte_count - prev_bytes) / dt, 2)
        self.stats["lines_per_s"] = round((self._line_count - prev_lines) / dt, 2)
        self.stats["last_line_age_s"] = round(time.time() - self._last_line_at, 3) if self._last_line_at else None
        self._stats_prev = (self._byte_count, self._line_count, now)

    def tail(self, limit=200):
        return list(self.lines)[-limit:]

    def send_command(self, cmd: str, timeout: float = 2.0) -> str:
        """Send a command line to the firmware and wait for a single-line response.

        The command is sent as ``cmd + '\\r\\n'``.  The method blocks until the
        firmware writes a non-empty line back (stripped of whitespace) or the
        timeout expires.  Returns the response string.  Raises RuntimeError when
        the UART is not connected or no response arrives before the timeout.

        This is the UART command-protocol layer for MPU bare-metal and MCU
        firmware that implement a simple request/response loop (e.g.
        ``SET_ADC 1 1500\\r\\n`` → ``OK\\r\\n``).  Raw bytes that arrive before
        the command are drained; the first line after the send is the reply.
        """
        sock = self._sock
        if sock is None:
            raise RuntimeError("UART is not connected")
        # Drain any pending bytes so the first line we read is the reply.
        sock.setblocking(False)
        try:
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
        except (BlockingIOError, OSError):
            pass
        finally:
            sock.setblocking(True)
            sock.settimeout(0.5)
        sock.sendall((cmd + "\r\n").encode("utf-8"))
        deadline = time.time() + timeout
        buf = ""
        while time.time() < deadline:
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                continue
            except OSError as e:
                raise RuntimeError(f"UART socket error: {e}") from e
            if not chunk:
                break
            buf += chunk.decode("utf-8", errors="replace")
            for line in buf.splitlines():
                line = line.strip()
                if line:
                    return line
        raise RuntimeError(f"UART command {cmd!r}: no response within {timeout}s")
