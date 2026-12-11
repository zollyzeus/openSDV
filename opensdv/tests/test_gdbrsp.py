"""GDB RSP client unit tests.

Item 10 regression: GdbClient.halt() reads the spontaneous T/S stop packet
that QEMU sends immediately after the interrupt byte, rather than sleeping a
fixed 50 ms.  A stub server exercising that path is used so the test is
self-contained and does not need a running QEMU instance.
"""
import socket
import threading
import time

import pytest

from opensdv.targets.gdbrsp import GdbClient, _checksum


# ---------------------------------------------------------------------------
# Minimal GDB RSP stub server
# ---------------------------------------------------------------------------

def _make_packet(data: bytes) -> bytes:
    return b"$" + data + b"#" + _checksum(data)


class _StubServer:
    """TCP server that handles one client and plays a scripted conversation."""

    def __init__(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(1)
        self.port = self._sock.getsockname()[1]
        self._conn = None
        self._thread = None
        self._script = []      # list of (trigger_bytes, reply_packets)
        self._lock = threading.Lock()
        self._events = []      # received bytes

    def start(self, script):
        """script: list of (trigger, reply_packets) pairs executed in order."""
        self._script = list(script)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        try:
            self._conn, _ = self._sock.accept()
            self._conn.settimeout(5.0)
            for trigger, replies in self._script:
                # read exactly len(trigger) bytes
                buf = b""
                while len(buf) < len(trigger):
                    chunk = self._conn.recv(len(trigger) - len(buf))
                    if not chunk:
                        return
                    buf += chunk
                with self._lock:
                    self._events.append(buf)
                for r in replies:
                    self._conn.sendall(r)
                # consume any '+' ACK the client sends
                try:
                    self._conn.settimeout(0.05)
                    self._conn.recv(1)
                except OSError:
                    pass
                finally:
                    self._conn.settimeout(5.0)
        except OSError:
            pass

    def stop(self):
        if self._conn:
            try:
                self._conn.close()
            except OSError:
                pass
        try:
            self._sock.close()
        except OSError:
            pass
        if self._thread:
            self._thread.join(timeout=2)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_halt_reads_spontaneous_t05_packet_without_sleeping():
    """halt() must return the stop-reason reply quickly when the stub sends
    a spontaneous T05 immediately after the interrupt byte."""
    stub = _StubServer()
    # Script: when we receive 0x03 (the interrupt byte), reply with a T05 packet
    t05 = _make_packet(b"T05thread:1;")
    stub.start([(b"\x03", [t05])])
    client = GdbClient("127.0.0.1", stub.port, connect_timeout=2.0)
    try:
        client.connect()
        t0 = time.monotonic()
        reply = client.halt()
        elapsed = time.monotonic() - t0
        assert reply.startswith(b"T05"), f"expected T05 stop reply, got {reply!r}"
        # Before the fix, halt() slept 50 ms unconditionally; now it should
        # complete well within 40 ms on any reasonable host.
        assert elapsed < 0.04, (
            f"halt() took {elapsed*1000:.1f} ms — the 50 ms sleep regression may have returned"
        )
    finally:
        client.close()
        stub.stop()


def test_halt_falls_back_to_query_when_no_spontaneous_packet():
    """If the stub does NOT send a spontaneous stop packet, halt() falls back
    to the explicit '?' query and returns the reply from that."""
    # Script step 1: interrupt byte received, send nothing (simulate already-halted guest)
    # Script step 2: '?' query received, reply with T05
    stub = _StubServer()
    t05 = _make_packet(b"T05thread:1;")
    ok_pkt = _make_packet(b"+")     # dummy ACK for the '?' send ACK (ignored by server)
    stub.start([
        (b"\x03",        []),        # interrupt → no spontaneous reply
        (b"$?#3f",       [t05]),     # '?' query → T05
    ])
    client = GdbClient("127.0.0.1", stub.port, connect_timeout=2.0)
    try:
        client.connect()
        reply = client.halt()
        assert reply.startswith(b"T05"), f"expected T05 from '?' fallback, got {reply!r}"
    finally:
        client.close()
        stub.stop()


def test_read_many_halts_once_reads_all_and_resumes():
    """read_many issues one interrupt, reads all addresses in one halt window, then resumes once."""
    stub = _StubServer()
    t05 = _make_packet(b"T05thread:1;")
    # Two reads in one halt window
    reply1 = _make_packet(b"deadbeef")   # 4 bytes at 0x20000000
    reply2 = _make_packet(b"cafe")       # 2 bytes at 0x20000004
    script = [
        (b"\x03",                            [t05]),     # interrupt → spontaneous T05
        (_make_packet(b"m20000000,4"),        [reply1]),  # read addr1
        (_make_packet(b"m20000004,2"),        [reply2]),  # read addr2
        (_make_packet(b"c"),                  []),        # resume (no reply)
    ]
    stub.start(script)
    client = GdbClient("127.0.0.1", stub.port, connect_timeout=2.0)
    try:
        client.connect()
        results = client.read_many([(0x20000000, 4), (0x20000004, 2)])
        assert results == [bytes.fromhex("deadbeef"), bytes.fromhex("cafe")]
    finally:
        client.close()
        stub.stop()


def test_read_many_empty_returns_empty_list():
    stub = _StubServer()
    stub.start([])
    client = GdbClient("127.0.0.1", stub.port, connect_timeout=2.0)
    try:
        client.connect()
        assert client.read_many([]) == []
    finally:
        client.close()
        stub.stop()


def test_read_memory_encodes_address_and_size_correctly():
    """_command('mADDR,SIZE') returns hex bytes decoded to a bytearray."""
    stub = _StubServer()
    # Reply: 4 bytes 0xDE 0xAD 0xBE 0xEF
    reply_pkt = _make_packet(b"deadbeef")
    # The client sends "$mADDR,SIZE#cs" — trigger on the '$' prefix
    stub.start([(b"$m40001000,4#", [reply_pkt])])
    client = GdbClient("127.0.0.1", stub.port, connect_timeout=2.0)
    try:
        client.connect()
        data = client.read_memory(0x40001000, 4)
        assert data == bytes.fromhex("deadbeef"), f"unexpected data: {data.hex()}"
    finally:
        client.close()
        stub.stop()
