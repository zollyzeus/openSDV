"""XCP on TCP (ASAM MCD-1 XCP, transport layer version 1): framing, the server (ECU side) and the master
(tester side).

Packet: LEN (2 bytes, little endian) | CTR (2 bytes) | payload. Command payloads start with the command
code (0xC0 and above); a response starts 0xFF (positive) or 0xFE (negative, followed by an error code).

Implemented: CONNECT, DISCONNECT, GET_STATUS, SET_MTA, SHORT_UPLOAD, SHORT_DOWNLOAD, UPLOAD, DOWNLOAD;
seed and key (GET_SEED, UNLOCK) guarding the CAL, DAQ and STIM resources; DAQ lists
(GET_DAQ_PROCESSOR_INFO, FREE_DAQ, ALLOC_DAQ, ALLOC_ODT, ALLOC_ODT_ENTRY, SET_DAQ_PTR, WRITE_DAQ,
SET_DAQ_LIST_MODE, START_STOP_DAQ_LIST, START_STOP_SYNCH, GET_DAQ_CLOCK) with periodic DTO packets
pushed by the server; STIM lists; page switching (SET_CAL_PAGE/GET_CAL_PAGE).

GET_DAQ_CLOCK returns microseconds elapsed since the XcpServer was constructed, as a 4-byte little-endian
uint32. Each DTO received by the master is timestamped with time.monotonic() at arrival.

Not implemented: DOWNLOAD_NEXT (block continuation), ECU-embedded timestamps in DTO payloads (EXT=1 mode),
and DAQ lists beyond the MAX_DAQ_LISTS cap.

DTO packets (server to master, and STIM packets master to server) carry an ODT PID as the first byte.
PIDs are below PID_LIMIT (0xC0), so they never collide with command codes. The PID of the first ODT of
a list is returned by START_STOP_DAQ_LIST, as real XCP slaves do.
"""
import collections
import queue
import random
import socket
import struct
import threading
import time

from opensdv.core import rtsched
from opensdv.protocols import security

CMD_CONNECT, CMD_DISCONNECT, CMD_GET_STATUS = 0xFF, 0xFE, 0xFD
CMD_SET_MTA, CMD_SHORT_UPLOAD, CMD_SHORT_DOWNLOAD = 0xF6, 0xF4, 0xF0
CMD_UPLOAD, CMD_DOWNLOAD = 0xF5, 0xF3
CMD_SET_CAL_PAGE, CMD_GET_CAL_PAGE = 0xEB, 0xEA
CMD_GET_SEED, CMD_UNLOCK = 0xF8, 0xF7
CMD_GET_DAQ_PROCESSOR_INFO, CMD_FREE_DAQ, CMD_ALLOC_DAQ = 0xDA, 0xD6, 0xD5
CMD_ALLOC_ODT, CMD_ALLOC_ODT_ENTRY, CMD_SET_DAQ_PTR = 0xD4, 0xD3, 0xE2
CMD_WRITE_DAQ, CMD_SET_DAQ_LIST_MODE, CMD_START_STOP_DAQ_LIST = 0xE1, 0xE0, 0xDE
CMD_START_STOP_SYNCH, CMD_GET_DAQ_CLOCK = 0xDD, 0xDC
CMD_GET_ID = 0xFA
POSITIVE, NEGATIVE = 0xFF, 0xFE
ERR_CMD_UNKNOWN, ERR_OUT_OF_RANGE, ERR_ACCESS_DENIED = 0x20, 0x22, 0x24
ERR_ACCESS_LOCKED, ERR_SEQUENCE, ERR_MEMORY_OVERFLOW = 0x25, 0x21, 0x10
MAX_CTO, MAX_DTO = 16, 16  # SHORT_DOWNLOAD header is 8 bytes, so 8 bytes of data fit
PID_LIMIT = 0xC0           # ODT PIDs are below this; command codes are at or above it
MAX_ODT_DATA = MAX_DTO - 1  # a DTO is PID + data
MAX_DAQ_LISTS = 4
RES_CAL, RES_DAQ, RES_STIM = 0x01, 0x04, 0x08
PROTECTED = RES_CAL | RES_DAQ | RES_STIM
SEED_LEN = 4
DEFAULT_EVENT_PERIODS_MS = {0: 10, 1: 100}

# Simulation-only seed-and-key algorithm (the platform's demo; a real ECU supplies its own via
# security.register). The tester side uses the same function, so the two agree.
security.register("xcp-demo", lambda seed: ((((seed << 7) | (seed >> 25)) & 0xFFFFFFFF) ^ 0x5A3CC3A5))


class XcpError(RuntimeError):
    def __init__(self, code):
        super().__init__(f"XCP error 0x{code:02X}")
        self.code = code


class _Nak(Exception):
    """Raised inside the server's command handling to produce a negative response."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _send(sock, ctr, payload):
    sock.sendall(struct.pack("<HH", len(payload), ctr) + payload)


def _recv(sock):
    header = _recv_exact(sock, 4)
    length, ctr = struct.unpack("<HH", header)
    return ctr, _recv_exact(sock, length)


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("XCP connection closed")
        buf += chunk
    return buf


class _DaqList:
    def __init__(self):
        self.odts = []          # per ODT: list of (address, size) entries, None until WRITE_DAQ fills them
        self.stim = False
        self.timestamp = False  # EXT=1: append 4-byte µs timestamp to first ODT of each DAQ tick
        self.event = 0
        self.prescaler = 1
        self.selected = False
        self.running = False
        self.first_pid = None


class XcpServer:
    """ECU side. `read(addr, n)` and `write(addr, data)` access the target; `may_read(addr, n)` and
    `may_write(addr, n)` decide access (the platform allows what the A2L describes, and writes only to
    CHARACTERISTICs). `event_periods_ms` maps DAQ event channels to their sample period. The CAL, DAQ
    and STIM resources are locked until the tester unlocks them with seed and key."""

    def __init__(self, read, write, may_read, may_write, host="127.0.0.1", port=0,
                 event_periods_ms=None, read_many=None, id_string="openSDV"):
        self.id_string = id_string
        self.read, self.write = read, write
        self.read_many = read_many   # optional: fn([(addr, size), ...]) -> [bytes, ...], one halt/resume
        self.may_read, self.may_write = may_read, may_write
        self.host, self.port = host, port
        self.event_periods_ms = dict(event_periods_ms or DEFAULT_EVENT_PERIODS_MS)
        self._start_time = time.monotonic()
        self.mta = 0
        self.connected = False
        self.dto_sent = 0
        self.dto_errors = 0
        self.stim_dropped = 0
        self._sock = None
        self._running = False
        self._conn = None
        self._lock = threading.RLock()       # guards DAQ/session state
        self._send_lock = threading.Lock()   # serialises writes to the connection
        self._unlocked = 0                  # bitmask of unlocked resources
        self._seed = None                    # (resource, seed) awaiting a key
        self._daq = []
        self._ptr = None                     # (list, odt, entry) set by SET_DAQ_PTR
        self._next_pid = 0
        self._cal_pages = {}                 # (segment, mode) -> page number
        self._pid_map = {}                   # pid -> (list index, odt index), running lists only
        self._dto_ctr = 0
        self._pending = set()
        self._queue = queue.Queue()
        self._sampler = None

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.listen(2)
        self._sock.settimeout(0.2)
        self.port = self._sock.getsockname()[1]
        self._running = True
        self._sampler = threading.Thread(target=self._sample_loop, daemon=True, name="xcp-daq-sampler")
        self._sampler.start()
        threading.Thread(target=self._accept, daemon=True, name="xcp-server").start()

    def stop(self):
        self._running = False
        with self._lock:
            self._stop_all_lists()
            self._daq = []
        self._queue.put(None)
        if self._sock:
            self._sock.close()
            self._sock = None

    def _accept(self):
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except (socket.timeout, OSError):
                continue
            conn.settimeout(None)  # the master may be quiet while DAQ streams; the session ends on disconnect
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        self._conn = conn
        try:
            while self._running:
                ctr, payload = _recv(conn)
                reply = self.handle(payload)
                if reply is not None:
                    with self._send_lock:
                        _send(conn, ctr, reply)
        except (ConnectionError, OSError, socket.timeout):
            pass
        finally:
            self._reset_session()
            if self._conn is conn:
                self._conn = None
            conn.close()

    def _reset_session(self):
        """A session ends with a disconnect: DAQ lists stop and the resources relock (as XCP requires)."""
        with self._lock:
            self.connected = False
            self._stop_all_lists()
            self._unlocked = 0
            self._seed = None

    # ----- command handling -------------------------------------------------------------------------

    def handle(self, p):
        """Returns the response payload, or None when there is no response (STIM packets)."""
        if not p:
            return bytes([NEGATIVE, ERR_OUT_OF_RANGE])
        cmd = p[0]
        if cmd == CMD_CONNECT:
            self.connected = True
            return bytes([POSITIVE, 0x00, 0x00, MAX_CTO, MAX_DTO & 0xFF, MAX_DTO >> 8, 0x10, 0x10])
        if cmd < PID_LIMIT:
            return self._stim_packet(p)
        if not self.connected:
            return bytes([NEGATIVE, ERR_ACCESS_LOCKED])
        try:
            with self._lock:
                return self._command(cmd, p)
        except _Nak as e:
            return bytes([NEGATIVE, e.code])
        except (IndexError, struct.error):
            return bytes([NEGATIVE, ERR_OUT_OF_RANGE])

    def _command(self, cmd, p):
        if cmd == CMD_DISCONNECT:
            self._reset_session()
            return bytes([POSITIVE])
        if cmd == CMD_GET_STATUS:
            return bytes([POSITIVE, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        if cmd == CMD_SET_MTA:
            self.mta = struct.unpack("<I", p[3:7])[0]
            return bytes([POSITIVE])
        if cmd == CMD_SHORT_UPLOAD:
            n, addr = p[1], struct.unpack("<I", p[3:7])[0]
            if n > MAX_CTO - 1:
                raise _Nak(ERR_OUT_OF_RANGE)
            if not self.may_read(addr, n):
                raise _Nak(ERR_ACCESS_DENIED)
            self.mta = addr + n
            return bytes([POSITIVE]) + self.read(addr, n)
        if cmd == CMD_SHORT_DOWNLOAD:
            n, addr, data = p[1], struct.unpack("<I", p[3:7])[0], p[7:]
            if len(data) != n or n > MAX_CTO - 8:
                raise _Nak(ERR_OUT_OF_RANGE)
            self._require(RES_CAL)
            if not self.may_write(addr, n):
                raise _Nak(ERR_ACCESS_DENIED)
            self.write(addr, data)
            return bytes([POSITIVE])
        if cmd == CMD_UPLOAD:
            n = p[1]
            if n == 0 or n > MAX_CTO - 1:
                raise _Nak(ERR_OUT_OF_RANGE)
            if not self.may_read(self.mta, n):
                raise _Nak(ERR_ACCESS_DENIED)
            data = self.read(self.mta, n)
            self.mta += n
            return bytes([POSITIVE]) + bytes(data)
        if cmd == CMD_DOWNLOAD:
            n, data = p[1], p[4:]
            if len(data) < n or n == 0 or n > MAX_CTO - 4:
                raise _Nak(ERR_OUT_OF_RANGE)
            self._require(RES_CAL)
            if not self.may_write(self.mta, n):
                raise _Nak(ERR_ACCESS_DENIED)
            self.write(self.mta, data[:n])
            self.mta += n
            return bytes([POSITIVE])
        if cmd == CMD_SET_CAL_PAGE:
            mode, segment, page = p[1], p[2], p[3]
            self._require(RES_CAL)
            self._cal_pages[(segment, mode)] = page
            return bytes([POSITIVE])
        if cmd == CMD_GET_CAL_PAGE:
            mode, segment = p[1], p[2]
            page = self._cal_pages.get((segment, mode), 0)
            return bytes([POSITIVE, 0, 0, page])
        if cmd == CMD_GET_SEED:
            resource = p[2]
            if resource not in (RES_CAL, RES_DAQ, RES_STIM):
                raise _Nak(ERR_OUT_OF_RANGE)
            if self._unlocked & resource:
                return bytes([POSITIVE, 0x00])
            seed = random.getrandbits(8 * SEED_LEN)
            self._seed = (resource, seed)
            return bytes([POSITIVE, SEED_LEN]) + seed.to_bytes(SEED_LEN, "little")
        if cmd == CMD_UNLOCK:
            length = p[1]
            key = int.from_bytes(p[2:2 + length], "little")
            if self._seed is None:
                raise _Nak(ERR_SEQUENCE)
            resource, seed = self._seed
            self._seed = None
            if key != security.get("xcp-demo")(seed) & 0xFFFFFFFF:
                raise _Nak(ERR_ACCESS_DENIED)
            self._unlocked |= resource
            return bytes([POSITIVE, self._locked_mask()])
        if cmd == CMD_GET_DAQ_PROCESSOR_INFO:
            # properties bit 0: dynamic configuration (ALLOC/FREE at run time)
            return bytes([POSITIVE, 0x01]) + struct.pack("<HHB", MAX_DAQ_LISTS,
                                                         len(self.event_periods_ms), 0)
        if cmd == CMD_FREE_DAQ:
            self._require_any_daq_resource()
            if any(l.running for l in self._daq):
                raise _Nak(ERR_SEQUENCE)
            self._daq = []
            self._next_pid = 0
            return bytes([POSITIVE])
        if cmd == CMD_ALLOC_DAQ:
            self._require(RES_DAQ)
            count = struct.unpack("<H", p[2:4])[0]
            if self._daq:
                raise _Nak(ERR_SEQUENCE)
            if count > MAX_DAQ_LISTS:
                raise _Nak(ERR_MEMORY_OVERFLOW)
            self._daq = [_DaqList() for _ in range(count)]
            return bytes([POSITIVE])
        if cmd == CMD_ALLOC_ODT:
            self._require(RES_DAQ)
            lst = self._list(p, 2)
            count = p[4]
            if lst.odts or count == 0:
                raise _Nak(ERR_SEQUENCE)
            lst.odts = [[] for _ in range(count)]
            return bytes([POSITIVE])
        if cmd == CMD_ALLOC_ODT_ENTRY:
            self._require(RES_DAQ)
            lst = self._list(p, 2)
            odt, count = self._odt(lst, p[4]), p[5]
            if lst.odts[odt] or count == 0 or count > MAX_ODT_DATA:
                raise _Nak(ERR_SEQUENCE)
            lst.odts[odt] = [None] * count
            return bytes([POSITIVE])
        if cmd == CMD_SET_DAQ_PTR:
            self._ptr = (struct.unpack("<H", p[2:4])[0], p[4], p[5])
            lst = self._daq[self._list_index(self._ptr[0])]
            self._odt(lst, self._ptr[1])
            if self._ptr[2] >= len(lst.odts[self._ptr[1]]):
                raise _Nak(ERR_OUT_OF_RANGE)
            return bytes([POSITIVE])
        if cmd == CMD_WRITE_DAQ:
            if p[1] != 0xFF:               # bit offset: only the byte-aligned form is supported
                raise _Nak(ERR_OUT_OF_RANGE)
            size, addr = p[2], struct.unpack("<I", p[4:8])[0]
            if size not in (1, 2, 4, 8):
                raise _Nak(ERR_OUT_OF_RANGE)
            if self._ptr is None:
                raise _Nak(ERR_SEQUENCE)
            daq, odt, idx = self._ptr
            lst = self._daq[self._list_index(daq)]
            if lst.running:
                raise _Nak(ERR_SEQUENCE)
            self._require(RES_STIM if lst.stim else RES_DAQ)
            allowed = self.may_write if lst.stim else self.may_read
            if not allowed(addr, size):
                raise _Nak(ERR_ACCESS_DENIED)
            entries = lst.odts[odt]
            entries[idx] = (addr, size)
            if sum(e[1] for e in entries if e) > MAX_ODT_DATA:
                entries[idx] = None
                raise _Nak(ERR_OUT_OF_RANGE)
            self._ptr = (daq, odt, idx + 1)  # the pointer advances after each element
            return bytes([POSITIVE])
        if cmd == CMD_SET_DAQ_LIST_MODE:
            lst = self._list(p, 2)
            if lst.running:
                raise _Nak(ERR_SEQUENCE)
            event = struct.unpack("<H", p[4:6])[0]
            prescaler = p[6]
            if event not in self.event_periods_ms or prescaler < 1:
                raise _Nak(ERR_OUT_OF_RANGE)
            lst.stim = bool(p[1] & 0x10)       # mode bit 4: direction, set means STIM
            lst.timestamp = bool(p[1] & 0x02)  # mode bit 1: TIMESTAMP (EXT=1), append 4-byte µs to first ODT
            lst.event, lst.prescaler = event, prescaler
            return bytes([POSITIVE])
        if cmd == CMD_START_STOP_DAQ_LIST:
            mode = p[1]
            index = self._list_index(struct.unpack("<H", p[2:4])[0])
            lst = self._daq[index]
            if mode == 0x00:                 # stop
                self._stop_list(index)
                return bytes([POSITIVE])
            if mode == 0x01:                 # start
                first = self._start_list(index)
                return bytes([POSITIVE, first])
            if mode == 0x02:                 # select, for START_STOP_SYNCH
                lst.selected = True
                return bytes([POSITIVE])
            raise _Nak(ERR_OUT_OF_RANGE)
        if cmd == CMD_START_STOP_SYNCH:
            mode = p[1]
            if mode == 0x00:
                self._stop_all_lists()
            elif mode == 0x01:
                for index, lst in enumerate(self._daq):
                    if lst.selected:
                        self._start_list(index)
            else:
                raise _Nak(ERR_OUT_OF_RANGE)
            return bytes([POSITIVE])
        if cmd == CMD_GET_DAQ_CLOCK:
            us = int((time.monotonic() - self._start_time) * 1_000_000) & 0xFFFFFFFF
            return bytes([POSITIVE, 0, 0, 0]) + struct.pack("<I", us)
        if cmd == CMD_GET_ID:
            # GET_ID: return ECU identification string embedded in response (mode bit 0 = 1)
            id_bytes = self.id_string.encode("ascii", errors="replace")
            length = len(id_bytes)
            # Response: FF 00 mode(0x01=embedded) 00 00 length(4 LE) [id_bytes]
            return bytes([POSITIVE, 0x00, 0x01, 0x00, 0x00]) + struct.pack("<I", length) + id_bytes
        raise _Nak(ERR_CMD_UNKNOWN)

    def _locked_mask(self):
        """Protection status: a bit set for each protected resource that is still locked."""
        return PROTECTED & ~self._unlocked

    def _require(self, resource):
        if not self._unlocked & resource:
            raise _Nak(ERR_ACCESS_DENIED)

    def _require_any_daq_resource(self):
        if not self._unlocked & (RES_DAQ | RES_STIM):
            raise _Nak(ERR_ACCESS_DENIED)

    def _list_index(self, daq):
        if daq >= len(self._daq):
            raise _Nak(ERR_OUT_OF_RANGE)
        return daq

    def _list(self, p, offset):
        return self._daq[self._list_index(struct.unpack("<H", p[offset:offset + 2])[0])]

    @staticmethod
    def _odt(lst, odt):
        if odt >= len(lst.odts):
            raise _Nak(ERR_OUT_OF_RANGE)
        return odt

    def _start_list(self, index):
        lst = self._daq[index]
        if lst.running:
            return lst.first_pid
        self._require(RES_STIM if lst.stim else RES_DAQ)
        if not lst.odts or any(not odt or None in odt for odt in lst.odts):
            raise _Nak(ERR_SEQUENCE)  # every ODT entry must be written before the list runs
        if not lst.stim:
            period_ms = self.event_periods_ms[lst.event] * lst.prescaler
        if self._next_pid + len(lst.odts) > PID_LIMIT:
            raise _Nak(ERR_OUT_OF_RANGE)
        lst.first_pid = self._next_pid
        self._next_pid += len(lst.odts)
        lst.running = True
        for k in range(len(lst.odts)):
            self._pid_map[lst.first_pid + k] = (index, k)
        if not lst.stim:
            rtsched.rt.register(self._task_name(index), period_ms, lambda i=index: self._request_sample(i))
        return lst.first_pid

    def _stop_list(self, index):
        lst = self._daq[index]
        if not lst.running:
            return
        lst.running = False
        for k in range(len(lst.odts)):
            self._pid_map.pop(lst.first_pid + k, None)
        if not lst.stim:
            rtsched.rt.unregister(self._task_name(index))

    def _stop_all_lists(self):
        for index in range(len(self._daq)):
            self._stop_list(index)
        self._pid_map.clear()
        if not any(l.running for l in self._daq):
            self._next_pid = 0

    def _task_name(self, index):
        return f"xcp-{id(self)}-daq{index}"

    # ----- periodic DAQ transmission ----------------------------------------------------------------

    def _request_sample(self, index):
        """Runs on the rt tick thread: it must not block, so it only queues the list for sampling."""
        with self._lock:
            if index in self._pending:
                return
            self._pending.add(index)
        self._queue.put(index)

    def _daq_timestamp_bytes(self):
        """4-byte little-endian µs since server start, for EXT=1 DTO timestamp (appended to first ODT)."""
        us = int((time.monotonic() - self._start_time) * 1_000_000) & 0xFFFFFFFF
        return struct.pack("<I", us)

    def _sample_loop(self):
        while True:
            index = self._queue.get()
            if index is None:
                return
            with self._lock:
                self._pending.discard(index)
                if index >= len(self._daq) or not self._daq[index].running:
                    continue
                lst = self._daq[index]
                snapshot = [list(odt) for odt in lst.odts]
                first_pid = lst.first_pid
                ts_bytes = self._daq_timestamp_bytes() if lst.timestamp else b""
            if self.read_many is not None:
                # Batch all ODT entry reads into a single halt/resume cycle.
                flat = [(addr, size) for odt_entries in snapshot for addr, size in odt_entries]
                try:
                    flat_data = self.read_many(flat)
                except Exception:
                    self.dto_errors += len(snapshot)
                    continue
                i = 0
                for k, entries in enumerate(snapshot):
                    n = len(entries)
                    payload = b"".join(flat_data[i:i + n])
                    if k == 0:
                        payload += ts_bytes  # timestamp appended to first ODT only
                    self._send_dto(first_pid + k, payload)
                    i += n
            else:
                for k, entries in enumerate(snapshot):
                    try:
                        data = b"".join(self.read(addr, size) for addr, size in entries)
                    except Exception:
                        self.dto_errors += 1
                        continue
                    if k == 0:
                        data += ts_bytes
                    self._send_dto(first_pid + k, data)

    def _send_dto(self, pid, data):
        conn = self._conn
        if conn is None:
            return
        with self._send_lock:
            self._dto_ctr = (self._dto_ctr + 1) & 0xFFFF
            try:
                _send(conn, self._dto_ctr, bytes([pid]) + data)
                self.dto_sent += 1
            except OSError:
                self.dto_errors += 1

    def _stim_packet(self, p):
        """Master to server STIM DTO: PID, then the data for the ODT's entries in order. No response."""
        with self._lock:
            mapping = self._pid_map.get(p[0])
            if not self.connected or mapping is None or not self._daq[mapping[0]].stim:
                self.stim_dropped += 1
                return None
            index, k = mapping
            lst = self._daq[index]
            if not self._unlocked & RES_STIM:
                self.stim_dropped += 1
                return None
            data, pos = p[1:], 0
            for addr, size in lst.odts[k]:
                if not self.may_write(addr, size) or pos + size > len(data):
                    self.stim_dropped += 1
                    return None
                self.write(addr, data[pos:pos + size])
                pos += size
        return None


class XcpMaster:
    """Tester side: one TCP connection. A reader thread separates DTO packets (PID below PID_LIMIT) from
    command responses, so DTOs that arrive while nothing is being sent are still collected.

    DTOs are stored as (monotonic_time, pid, data, ts_us) where `ts_us` is the ECU-side µs timestamp
    stripped from the last 4 bytes when the list was started with timestamp=True, or None otherwise."""

    def __init__(self, host, port, timeout=5.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(None)
        self._timeout = timeout
        self._ctr = 0
        self._lock = threading.Lock()
        self._responses = queue.Queue()
        self._dtos = collections.deque()
        self._dto_cv = threading.Condition()
        self._timestamp_pids = set()  # PIDs of first-ODT DTOs that carry a 4-byte EXT=1 timestamp
        threading.Thread(target=self._read_loop, daemon=True, name="xcp-master-reader").start()

    def _read_loop(self):
        try:
            while True:
                _, reply = _recv(self.sock)
                if reply and reply[0] < PID_LIMIT:
                    pid = reply[0]
                    data = bytes(reply[1:])
                    ts_us = None
                    if pid in self._timestamp_pids and len(data) >= 4:
                        ts_us = struct.unpack("<I", data[-4:])[0]
                        data = data[:-4]
                    with self._dto_cv:
                        self._dtos.append((time.monotonic(), pid, data, ts_us))
                        self._dto_cv.notify_all()
                else:
                    self._responses.put(reply)
        except (ConnectionError, OSError):
            self._responses.put(None)

    def close(self):
        try:
            self.command(bytes([CMD_DISCONNECT]))
        except (OSError, XcpError, queue.Empty, ConnectionError):
            pass
        self.sock.close()

    def command(self, payload):
        with self._lock:
            self._ctr = (self._ctr + 1) & 0xFFFF
            _send(self.sock, self._ctr, payload)
            try:
                reply = self._responses.get(timeout=self._timeout)
            except queue.Empty:
                raise TimeoutError("no XCP response") from None
        if reply is None:
            raise ConnectionError("XCP connection closed")
        if not reply:
            raise ConnectionError("empty XCP response")
        if reply[0] == NEGATIVE:
            raise XcpError(reply[1])
        return reply

    def connect(self):
        r = self.command(bytes([CMD_CONNECT, 0x00]))
        return {"max_cto": r[3], "max_dto": r[4] | (r[5] << 8), "protocol_version": r[6]}

    def get_status(self):
        return self.command(bytes([CMD_GET_STATUS]))[1:]

    def get_id(self, request_type=0x01) -> str:
        """GET_ID: request the ECU identification string.

        request_type 0x01 = ASCII string (the most common use).
        Returns the ID as a decoded string; on a server that embeds the data (mode bit 0 = 1)
        it is read directly from the response; otherwise it is fetched via UPLOAD from MTA.
        """
        r = self.command(bytes([CMD_GET_ID, 0x00, 0x00, request_type]))
        # r[0]=POSITIVE, r[1]=reserved, r[2]=mode, r[3..4]=reserved, r[5..8]=length (LE)
        if len(r) < 9:
            return ""
        mode = r[2]
        length = struct.unpack("<I", r[5:9])[0]
        if length == 0:
            return ""
        if mode & 0x01:
            # Embedded: data follows length bytes
            return r[9:9 + length].decode("ascii", errors="replace")
        # Data is at MTA: use UPLOAD
        data = self.upload(0, length)
        return data.decode("ascii", errors="replace")

    def short_upload(self, address, size):
        return self.command(bytes([CMD_SHORT_UPLOAD, size, 0x00]) + struct.pack("<I", address))[1:]

    def short_download(self, address, data: bytes):
        self.command(bytes([CMD_SHORT_DOWNLOAD, len(data), 0x00]) + struct.pack("<I", address) + bytes(data))

    def set_mta(self, address):
        self.command(bytes([CMD_SET_MTA, 0x00, 0x00]) + struct.pack("<I", address))

    def upload(self, address, size) -> bytes:
        """Block upload: SET_MTA then one or more UPLOAD commands. Returns all `size` bytes."""
        self.set_mta(address)
        data = b""
        remaining = size
        while remaining > 0:
            chunk = min(remaining, MAX_CTO - 1)
            r = self.command(bytes([CMD_UPLOAD, chunk, 0x00, 0x00]))
            data += r[1:1 + chunk]
            remaining -= chunk
        return data

    def download(self, address, data: bytes):
        """Block download: SET_MTA then one or more DOWNLOAD commands."""
        self.set_mta(address)
        offset = 0
        while offset < len(data):
            chunk = bytes(data[offset:offset + MAX_CTO - 4])
            self.command(bytes([CMD_DOWNLOAD, len(chunk), 0x00, 0x00]) + chunk)
            offset += len(chunk)

    def set_cal_page(self, segment, page, mode=0x03):
        self.command(bytes([CMD_SET_CAL_PAGE, mode, segment, page]))

    def get_cal_page(self, segment, mode=0x03) -> int:
        r = self.command(bytes([CMD_GET_CAL_PAGE, mode, segment]))
        return r[3]

    # seed and key
    def unlock(self, resource, key_fn=None):
        """Get a seed for `resource` (RES_CAL, RES_DAQ or RES_STIM), compute the key and unlock it.
        Returns the protection status (bits still locked)."""
        r = self.command(bytes([CMD_GET_SEED, 0x00, resource]))
        if r[1] == 0:
            return None                        # the server has no seed: the resource is already unlocked
        seed = int.from_bytes(r[2:2 + r[1]], "little")
        key = (key_fn or security.get("xcp-demo"))(seed) & 0xFFFFFFFF
        reply = self.command(bytes([CMD_UNLOCK, SEED_LEN]) + key.to_bytes(SEED_LEN, "little"))
        return reply[1]

    # DAQ
    def processor_info(self):
        r = self.command(bytes([CMD_GET_DAQ_PROCESSOR_INFO]))
        max_daq, max_event = struct.unpack("<HH", r[2:6])
        return {"max_daq": max_daq, "max_event": max_event}

    def alloc_daq(self, count):
        self.command(bytes([CMD_ALLOC_DAQ, 0x00]) + struct.pack("<H", count))

    def alloc_odt(self, daq, count):
        self.command(bytes([CMD_ALLOC_ODT, 0x00]) + struct.pack("<H", daq) + bytes([count]))

    def alloc_odt_entry(self, daq, odt, count):
        self.command(bytes([CMD_ALLOC_ODT_ENTRY, 0x00]) + struct.pack("<H", daq) + bytes([odt, count]))

    def set_daq_ptr(self, daq, odt, idx):
        self.command(bytes([CMD_SET_DAQ_PTR, 0x00]) + struct.pack("<H", daq) + bytes([odt, idx]))

    def write_daq(self, address, size):
        self.command(bytes([CMD_WRITE_DAQ, 0xFF, size, 0x00]) + struct.pack("<I", address))

    def set_daq_list_mode(self, daq, event, prescaler=1, stim=False, timestamp=False):
        """Configure a DAQ list. `timestamp=True` requests EXT=1: server appends 4-byte µs to first ODT."""
        mode = 0x00
        if stim:
            mode |= 0x10   # bit 4: STIM direction
        if timestamp:
            mode |= 0x02   # bit 1: TIMESTAMP (EXT=1)
        self.command(bytes([CMD_SET_DAQ_LIST_MODE, mode]) + struct.pack("<HH", daq, event)
                     + bytes([prescaler, 0x00]))

    def start_daq_list(self, daq, timestamp=False):
        """Start a DAQ list; returns the PID of its first ODT.

        Pass `timestamp=True` if the list was configured with `set_daq_list_mode(timestamp=True)`:
        the master will then strip the 4-byte EXT=1 timestamp from received DTOs automatically.
        """
        pid = self.command(bytes([CMD_START_STOP_DAQ_LIST, 0x01]) + struct.pack("<H", daq))[1]
        if timestamp:
            self._timestamp_pids.add(pid)
        return pid

    def stop_daq_list(self, daq):
        # Remove any timestamp PID that was assigned to this list (PID is not tracked per-list here;
        # a full free_daq clears all, and a stop/restart via start_daq_list re-registers as needed).
        self.command(bytes([CMD_START_STOP_DAQ_LIST, 0x00]) + struct.pack("<H", daq))

    def free_daq(self):
        self._timestamp_pids.clear()
        self.command(bytes([CMD_FREE_DAQ, 0x00, 0x00, 0x00]))

    def select_daq_list(self, daq):
        self.command(bytes([CMD_START_STOP_DAQ_LIST, 0x02]) + struct.pack("<H", daq))

    def start_stop_synch(self, mode):
        self.command(bytes([CMD_START_STOP_SYNCH, mode]))

    def get_daq_clock(self):
        """Return the server's DAQ clock in microseconds (uint32, wraps at ~71 minutes)."""
        r = self.command(bytes([CMD_GET_DAQ_CLOCK]))
        return struct.unpack("<I", r[4:8])[0]

    def take_dtos(self):
        """All DTOs received since the last call: [(monotonic_time, pid, data, ts_us)].

        `ts_us` is the ECU-side microsecond timestamp (uint32) when EXT=1 was requested, else None.
        """
        with self._dto_cv:
            out = list(self._dtos)
            self._dtos.clear()
        return out

    def wait_dtos(self, count, timeout=5.0):
        """Block until `count` DTOs are collected (or the timeout passes); they stay queued for take_dtos."""
        deadline = time.monotonic() + timeout
        with self._dto_cv:
            while len(self._dtos) < count:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self._dto_cv.wait(left)
            return len(self._dtos)

    def stim_send(self, pid, data: bytes):
        """Send one STIM packet. The server gives no response to STIM packets."""
        with self._lock:
            self._ctr = (self._ctr + 1) & 0xFFFF
            _send(self.sock, self._ctr, bytes([pid]) + bytes(data))

    def stim_periodic(self, pid, data_fn, period_ms):
        """Push STIM packets at `period_ms` intervals via rtsched.

        `data_fn()` is called on each tick and must return bytes without blocking.
        Returns the task name to pass to stim_periodic_stop()."""
        name = f"xcp-stim-{id(self)}-{pid}"

        def _tick():
            try:
                self.stim_send(pid, data_fn())
            except (OSError, ConnectionError):
                rtsched.rt.unregister(name)

        rtsched.rt.register(name, period_ms, _tick)
        return name

    def stim_periodic_stop(self, name):
        """Stop a periodic STIM task started by stim_periodic()."""
        try:
            rtsched.rt.unregister(name)
        except KeyError:
            pass


# ---------------------------------------------------------------------------
# XCP-on-CAN transport (ASAM MCD-1 XCP Part 3)
# ---------------------------------------------------------------------------
# CAN frame layout: arbitration_id = CMD_ID (master→slave) or RES_ID (slave→master).
# Payload is the raw XCP packet with NO TCP-style LEN/CTR header; the 8-byte CAN
# payload IS the XCP packet directly.  Max payload = 8 bytes (classic CAN).
# ---------------------------------------------------------------------------

_CAN_FRAME = struct.Struct("=IB3x8s")  # can_id(I) dlc(B) pad(3x) data(8s)
_CAN_EFF = 0x80000000
_CAN_MTU = 16


class XcpCanServer:
    """XCP slave (ECU side) over a SocketCAN interface.

    Wraps an XcpServer instance and replaces its TCP transport with SocketCAN.
    The XCP protocol logic (handle(), _command(), DAQ, STIM, seed/key) is fully
    reused from XcpServer — only the frame send/receive loop is new.

    Parameters
    ----------
    xcp_server : XcpServer
        Pre-configured XcpServer instance (read/write callbacks, etc.).
        It must NOT have been start()ed (this class manages its own socket).
    iface : str
        SocketCAN interface name (e.g. "vcan0", "can0").
    cmd_id : int
        CAN ID of master → slave frames (the server listens for these).
    res_id : int
        CAN ID of slave → master response frames.
    """

    def __init__(self, xcp_server: "XcpServer", iface: str = "vcan0",
                 cmd_id: int = 0x600, res_id: int = 0x700):
        self._srv = xcp_server
        self.iface = iface
        self.cmd_id = cmd_id
        self.res_id = res_id
        self._running = False
        self._rx_sock = None
        self._tx_sock = None
        self._thread = None

    def start(self):
        """Open sockets and start the serve loop thread."""
        self._rx_sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self._tx_sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self._rx_sock.settimeout(0.1)
        self._rx_sock.bind((self.iface,))
        self._tx_sock.bind((self.iface,))
        # Filter: only accept CMD_ID frames
        import struct as _s
        flt = _s.pack("=II", self.cmd_id & 0x1FFFFFFF, 0x1FFFFFFF)
        self._rx_sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER, flt)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="xcp-can-server")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
        if self._rx_sock:
            self._rx_sock.close()
        if self._tx_sock:
            self._tx_sock.close()

    def _loop(self):
        while self._running:
            try:
                raw = self._rx_sock.recv(_CAN_MTU)
            except socket.timeout:
                continue
            except OSError:
                break
            if len(raw) < _CAN_MTU:
                continue
            can_id, dlc, data = _CAN_FRAME.unpack(raw)
            payload = data[:dlc]
            reply = self._srv.handle(payload)
            if reply is not None:
                out = reply[:8].ljust(8, b"\x00")
                tx_frame = _CAN_FRAME.pack(self.res_id, len(out), out)
                try:
                    self._tx_sock.send(tx_frame)
                except OSError:
                    pass


class XcpCanMaster:
    """XCP master (tester side) over a SocketCAN interface.

    Sends commands as CAN frames on CMD_ID; receives responses on RES_ID.
    Provides the same high-level API as XcpMaster (connect, get_id, short_upload, etc.)
    so tests can swap transports without changing test logic.

    Parameters
    ----------
    iface : str
        SocketCAN interface (must be up: vcan0, can0, …).
    cmd_id : int
        CAN ID for master → slave frames.
    res_id : int
        CAN ID for slave → master response frames.
    timeout : float
        Per-command timeout in seconds.
    """

    def __init__(self, iface: str = "vcan0", cmd_id: int = 0x600, res_id: int = 0x700,
                 timeout: float = 2.0):
        self.iface = iface
        self.cmd_id = cmd_id
        self.res_id = res_id
        self._timeout = timeout
        self._tx_sock = None
        self._rx_sock = None
        self._lock = threading.Lock()
        self._responses: "queue.Queue[bytes | None]" = queue.Queue()
        self._reader_thread = None

    def open(self):
        """Open sockets and start the response-reader thread."""
        self._tx_sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self._rx_sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self._tx_sock.bind((self.iface,))
        self._rx_sock.settimeout(0.1)
        self._rx_sock.bind((self.iface,))
        import struct as _s
        flt = _s.pack("=II", self.res_id & 0x1FFFFFFF, 0x1FFFFFFF)
        self._rx_sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER, flt)
        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True,
                                               name="xcp-can-master-reader")
        self._reader_thread.start()

    def close(self):
        try:
            self.command(bytes([CMD_DISCONNECT]))
        except (OSError, XcpError, queue.Empty, TimeoutError):
            pass
        if self._tx_sock:
            self._tx_sock.close()
        if self._rx_sock:
            self._rx_sock.close()

    def _read_loop(self):
        while True:
            try:
                raw = self._rx_sock.recv(_CAN_MTU)
            except socket.timeout:
                continue
            except OSError:
                self._responses.put(None)
                break
            if len(raw) < _CAN_MTU:
                continue
            can_id, dlc, data = _CAN_FRAME.unpack(raw)
            self._responses.put(bytes(data[:dlc]))

    def command(self, payload: bytes) -> bytes:
        with self._lock:
            out = payload[:8].ljust(8, b"\x00")
            frame = _CAN_FRAME.pack(self.cmd_id, len(payload[:8]), out)
            self._tx_sock.send(frame)
            try:
                reply = self._responses.get(timeout=self._timeout)
            except queue.Empty:
                raise TimeoutError("no XCP CAN response") from None
        if reply is None:
            raise ConnectionError("XCP CAN connection closed")
        if not reply:
            raise ConnectionError("empty XCP CAN response")
        if reply[0] == NEGATIVE:
            raise XcpError(reply[1])
        return reply

    def connect(self):
        r = self.command(bytes([CMD_CONNECT, 0x00]))
        return {"max_cto": r[3], "max_dto": r[4] | (r[5] << 8)}

    def disconnect(self):
        try:
            self.command(bytes([CMD_DISCONNECT]))
        except (XcpError, TimeoutError):
            pass

    def get_id(self, request_type: int = 0x01) -> str:
        """GET_ID over CAN — embedded mode (mode bit 0 = 1) only; MTA not reachable on 8-byte CAN."""
        r = self.command(bytes([CMD_GET_ID, 0x00, 0x00, request_type]))
        if len(r) < 9:
            return ""
        length = struct.unpack("<I", r[5:9])[0]
        if length == 0 or not (r[2] & 0x01):
            return ""
        return r[9:9 + length].decode("ascii", errors="replace")

    def short_upload(self, address: int, size: int) -> bytes:
        r = self.command(bytes([CMD_SHORT_UPLOAD, size, 0x00]) + struct.pack("<I", address))
        return bytes(r[1:1 + size])

    def short_download(self, address: int, data: bytes):
        self.command(bytes([CMD_SHORT_DOWNLOAD, len(data), 0x00]) + struct.pack("<I", address) + data)
