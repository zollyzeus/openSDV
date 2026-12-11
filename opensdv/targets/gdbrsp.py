"""Minimal GDB remote serial protocol client, enough to halt, read and write guest memory and resume.

QEMU exposes it with `-gdb tcp:HOST:PORT`. Packets are `$data#cs` with a two-digit modulo-256 checksum,
acknowledged with `+`. Ctrl-C (0x03) halts the guest; `c` resumes it.
"""
import socket
import threading
import time


class GdbError(RuntimeError):
    pass


def _checksum(data: bytes) -> bytes:
    return f"{sum(data) & 0xFF:02x}".encode()


class GdbClient:
    def __init__(self, host, port, connect_timeout=15.0):
        self.host, self.port = host, port
        self.connect_timeout = connect_timeout
        self._sock = None
        self._lock = threading.Lock()

    def connect(self):
        deadline = time.time() + self.connect_timeout
        while True:
            try:
                self._sock = socket.create_connection((self.host, self.port), timeout=5)
                return
            except OSError:
                if time.time() > deadline:
                    raise GdbError("GDB stub did not accept a connection")
                time.sleep(0.2)

    def close(self):
        if self._sock:
            self._sock.close()
            self._sock = None

    def _read_packet(self):
        buf = b""
        while True:
            c = self._sock.recv(1)
            if not c:
                raise GdbError("GDB connection closed")
            if c == b"$":
                break
        while True:
            c = self._sock.recv(1)
            if not c:
                raise GdbError("GDB connection closed")
            if c == b"#":
                break
            buf += c
        self._sock.recv(2)           # checksum (trusted over a local socket)
        self._sock.sendall(b"+")
        return buf

    def _send(self, data: bytes):
        self._sock.sendall(b"$" + data + b"#" + _checksum(data))

    def _command(self, data: bytes):
        if self._sock is None:
            self.connect()
        with self._lock:
            self._send(data)
            while True:
                reply = self._read_packet()
                # skip asynchronous stop packets left over from an interrupt; a stop-reason query
                # legitimately answers with one
                if data != b"?" and reply[:1] in (b"T", b"S"):
                    continue
                if reply:
                    return reply

    def halt(self):
        """Interrupt the guest and wait for its stop-reason reply.

        QEMU sends a spontaneous T05 stop packet after processing the interrupt.  We read
        that packet directly instead of sleeping a fixed 50 ms; this reduces DAQ read
        latency from ~50 ms to the GDB round-trip time (~1-3 ms).

        If the spontaneous packet does not arrive within 100 ms (e.g. the guest was already
        halted, or the stub is unusual), we fall back to sending an explicit `?` query.
        """
        if self._sock is None:
            self.connect()
        with self._lock:
            self._sock.sendall(b"\x03")
            # Read the spontaneous T/S stop packet with a short timeout.
            prev_timeout = self._sock.gettimeout()
            self._sock.settimeout(0.1)
            try:
                reply = self._read_packet()
                if reply[:1] in (b"T", b"S"):
                    return reply
            except OSError:
                pass  # timeout or closed — fall through to the ? query
            finally:
                self._sock.settimeout(prev_timeout)
        # Fallback: explicit stop-reason query (also flushes any queued packets).
        return self._command(b"?")

    def resume(self):
        with self._lock:
            self._send(b"c")

    def single_step(self):
        """Execute one guest instruction and wait for the stop reply (`s` packet)."""
        if self._sock is None:
            self.connect()
        with self._lock:
            self._send(b"s")
            return self._read_packet()

    def read_memory(self, address, size):
        reply = self._command(f"m{address:x},{size:x}".encode())
        if reply.startswith(b"E"):
            raise GdbError(f"read failed at 0x{address:X}: {reply.decode()}")
        return bytes.fromhex(reply.decode())

    def write_memory(self, address, data: bytes):
        reply = self._command(f"M{address:x},{len(data):x}:".encode() + data.hex().encode())
        if reply != b"OK":
            raise GdbError(f"write failed at 0x{address:X}: {reply.decode(errors='replace')}")

    def read_many(self, entries, resume=True):
        """Halt once, read all (address, size) pairs, optionally resume.

        Returns list[bytes] in entries order. One halt/resume pair for any number
        of reads — DAQ sampling costs one GDB round-trip instead of one per ODT entry.
        """
        if not entries:
            return []
        if self._sock is None:
            self.connect()
        with self._lock:
            self._sock.sendall(b"\x03")
            prev_timeout = self._sock.gettimeout()
            self._sock.settimeout(0.1)
            try:
                reply = self._read_packet()
                if reply[:1] not in (b"T", b"S"):
                    pass
            except OSError:
                pass
            finally:
                self._sock.settimeout(prev_timeout)
            results = []
            for address, size in entries:
                self._send(f"m{address:x},{size:x}".encode())
                reply = self._read_packet()
                if reply.startswith(b"E"):
                    if resume:
                        self._send(b"c")
                    raise GdbError(f"read failed at 0x{address:X}: {reply.decode()}")
                results.append(bytes.fromhex(reply.decode()))
            if resume:
                self._send(b"c")
            return results
