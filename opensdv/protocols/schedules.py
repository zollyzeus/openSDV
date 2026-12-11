"""LIN and FlexRay schedules, emulated on vcan0 in reserved ID ranges so they appear in the bus trace.

  LIN header  id -> CAN id 0x600 + id   (master sends an empty header frame)
  LIN response id -> CAN id 0x640 + id  (the slave answering that header)
  FlexRay static slot n -> CAN id 0x700 + n    (static segment, cycle-based, n in 0..127)
  FlexRay dynamic minislot n -> CAN id 0x780 + n (dynamic segment, n in 0..127; sent only when pending)

Master-published entries (with data) send the data on the header ID, as before.
"""
import threading
import time

import opensdv.core.can_io as can_io

LIN_BASE, FLEXRAY_BASE = 0x600, 0x700
FLEXRAY_DYN_BASE = 0x780


LIN_RESP_BASE = 0x640


def classify(can_id):
    if LIN_BASE <= can_id < LIN_BASE + 0x80:
        return "LIN"
    if FLEXRAY_BASE <= can_id < FLEXRAY_BASE + 0x100:
        return "FlexRay"
    return "CAN"


class _Schedule:
    def __init__(self, channel):
        self.channel = channel
        self._sock = None
        self._thread = None
        self._running = False
        self.cycles = 0

    def _start(self, body):
        self._sock = can_io.open_socket(self.channel, recv_own=False, timeout=0.2)
        self._running = True
        self._thread = threading.Thread(target=body, daemon=True, name=type(self).__name__)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._sock:
            self._sock.close()
            self._sock = None


# LIN go-to-sleep frame: ID 0x3C with master-request data (ISO 17987 §8.2.3)
_LIN_SLEEP_ID   = 0x3C
_LIN_SLEEP_DATA = bytes([0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
# LIN wakeup: dominant pulse signalled as a single-byte frame on the reserved CAN ID
_LIN_WAKEUP_ID  = 0x3F
_LIN_WAKEUP_DATA = bytes([0xF0])


def _parse_lin_table(raw):
    """Validate and normalise a list of schedule table dicts."""
    table = []
    for e in raw:
        frame_id = int(e["frame_id"])
        slot = int(e.get("slot_ms", 10))
        data = bytes.fromhex(e["data"]) if e.get("data") is not None else None
        if not 0 <= frame_id <= 0x3F or (data is not None and len(data) > 8) or slot <= 0:
            raise ValueError("LIN frame id must be 0..63, data <= 8 bytes, slot_ms > 0")
        table.append({"frame_id": frame_id, "slot_ms": slot, "data": data})
    return table


class LinMaster(_Schedule):
    """Software LIN master with named schedule switching and SLEEP/WAKEUP state machine.

    Named schedules
    ---------------
    Pass ``schedules={"normal": [...], "init": [...]}`` to register multiple
    tables by name.  Call ``set_schedule(name)`` at any time to switch; the
    change takes effect at the start of the next frame slot.

    SLEEP / WAKEUP
    --------------
    ``send_sleep()`` transmits the LIN go-to-sleep frame (ID 0x3C, data 0x00
    0xFF…) and idles the loop.  ``send_wakeup()`` sends the wakeup pulse (ID
    0x3F, data 0xF0) and resumes normal scheduling.

    Backward-compatible: ``LinMaster(channel, table)`` still works as before.
    """

    def __init__(self, channel, table=None, *, schedules=None):
        super().__init__(channel)
        # Build named schedule registry
        self._schedules: dict = {}
        if schedules:
            for sname, stab in schedules.items():
                self._schedules[sname] = _parse_lin_table(stab)
        if table is not None:
            parsed = _parse_lin_table(table)
            self._schedules.setdefault("default", parsed)
        elif not self._schedules:
            raise ValueError("LinMaster needs a table= or schedules= argument")
        self._active_name: str = next(iter(self._schedules))
        self._table_lock = threading.Lock()
        self.responses = {}   # frame_id -> last response data received from a slave
        self._sleeping = False

    @property
    def table(self):
        with self._table_lock:
            return self._schedules[self._active_name]

    # ── named schedule API ────────────────────────────────────────────────────

    def add_schedule(self, name: str, table) -> None:
        """Register (or replace) a named schedule table."""
        with self._table_lock:
            self._schedules[name] = _parse_lin_table(table)

    def set_schedule(self, name: str) -> None:
        """Switch to a named schedule (takes effect at the next slot boundary)."""
        with self._table_lock:
            if name not in self._schedules:
                raise KeyError(f"LinMaster: unknown schedule '{name}'")
            self._active_name = name

    def get_active_schedule(self) -> str:
        """Return the name of the currently active schedule."""
        with self._table_lock:
            return self._active_name

    # ── SLEEP / WAKEUP ────────────────────────────────────────────────────────

    def send_sleep(self) -> None:
        """Transmit the LIN go-to-sleep frame (ID 0x3C) and idle the schedule loop."""
        self._sleeping = True
        if self._sock:
            self._sock.send(can_io.encode(LIN_BASE + _LIN_SLEEP_ID, _LIN_SLEEP_DATA))

    def send_wakeup(self) -> None:
        """Transmit the LIN wakeup pulse (ID 0x3F) and resume normal scheduling."""
        if self._sock:
            self._sock.send(can_io.encode(LIN_BASE + _LIN_WAKEUP_ID, _LIN_WAKEUP_DATA))
        self._sleeping = False

    # ── internal loop ─────────────────────────────────────────────────────────

    def start(self):
        self._start(self._loop)

    def _loop(self):
        while self._running:
            if self._sleeping:
                time.sleep(0.01)
                continue
            for e in self.table:
                if not self._running or self._sleeping:
                    break
                if e["data"] is not None:
                    self._sock.send(can_io.encode(LIN_BASE + e["frame_id"], e["data"]))
                else:
                    self._sock.send(can_io.encode(LIN_BASE + e["frame_id"], b""))  # header
                    self._collect_response(e["frame_id"], e["slot_ms"] / 1000.0)
                time.sleep(e["slot_ms"] / 1000.0)
            self.cycles += 1

    def _collect_response(self, frame_id, slot_s):
        end = time.time() + slot_s
        while time.time() < end and self._running:
            try:
                cid, data = can_io.decode(self._sock.recv(can_io.RECV_SIZE))
            except TimeoutError:
                continue
            if cid == LIN_RESP_BASE + frame_id:
                self.responses[frame_id] = data
                return


class LinSlave(_Schedule):
    """Software LIN slave: answers the master's header for each frame ID it publishes."""

    def __init__(self, channel, responses):
        super().__init__(channel)
        self.responses = {int(str(k), 0): bytes.fromhex(v) for k, v in responses.items()}  # keys: 0x10 or 16
        for fid, data in self.responses.items():
            if not 0 <= fid <= 0x3F or len(data) > 8:
                raise ValueError("LIN frame id must be 0..63 and response at most 8 bytes")
        self.answered = 0

    def start(self):
        self._start(self._loop)

    def _loop(self):
        while self._running:
            try:
                cid, data = can_io.decode(self._sock.recv(can_io.RECV_SIZE))
            except TimeoutError:
                continue
            if LIN_BASE <= cid < LIN_BASE + 0x40 and not data:
                fid = cid - LIN_BASE
                if fid in self.responses:
                    self._sock.send(can_io.encode(LIN_RESP_BASE + fid, self.responses[fid]))
                    self.answered += 1


class FlexRayCluster(_Schedule):
    """Software FlexRay cluster on absolute deadlines.

    Each cycle is laid out as: STATIC segment (the `slots`, equally spaced) followed by a DYNAMIC segment of
    `dynamic_slots` minislots, each `minislot_ms` long. Without dynamic slots the static segment spans the whole
    cycle, as before.

    Dynamic segment model:
      * minislots run in ascending slot-ID order (lower ID = higher priority, as per the FlexRay spec);
      * a minislot transmits a frame only if data is pending for its id (`set_dynamic_pending`), and the pending
        data is consumed by that one transmission; otherwise the minislot is skipped and time advances;
      * `max_dynamic_slots` caps how many minislots actually fire per cycle (None = no limit), modelling the
        FlexRay MAX_DYNAMIC_SLOT_IDX parameter.
    """

    def __init__(self, channel, cycle_ms, slots, dynamic_slots=(), minislot_ms=0.1,
                 max_dynamic_slots=None):
        super().__init__(channel)
        self.cycle_ms = float(cycle_ms)
        self.slots = [{"slot": int(s["slot"]), "data": bytes.fromhex(s["data"])} for s in slots]
        self.dynamic_slots = sorted(int(d) for d in dynamic_slots)
        self.minislot_ms = float(minislot_ms)
        self.max_dynamic_slots = int(max_dynamic_slots) if max_dynamic_slots is not None else None
        self._pending = {}           # dynamic slot id -> bytes waiting for that slot's next minislot
        self._pending_lock = threading.Lock()
        self.dynamic_frames = 0      # frames actually sent in the dynamic segment
        self.dynamic_skipped = 0     # minislots that came up with nothing pending
        if self.cycle_ms <= 0 or any(not 0 <= s["slot"] < 0x80 for s in self.slots):
            raise ValueError("cycle_ms must be > 0 and static slots in 0..127")
        if len(set(self.dynamic_slots)) != len(self.dynamic_slots) or any(not 0 <= d < 0x80 for d in self.dynamic_slots):
            raise ValueError("dynamic slots must be unique ids in 0..127")
        if self.minislot_ms <= 0:
            raise ValueError("minislot_ms must be > 0")
        if self.max_dynamic_slots is not None and self.max_dynamic_slots <= 0:
            raise ValueError("max_dynamic_slots must be > 0")
        active_dyn = len(self.dynamic_slots) if self.max_dynamic_slots is None else min(
            len(self.dynamic_slots), self.max_dynamic_slots)
        self.static_ms = self.cycle_ms - active_dyn * self.minislot_ms
        if self.dynamic_slots and self.static_ms <= 0:
            raise ValueError("dynamic segment does not fit in the cycle (reduce dynamic_slots or minislot_ms)")

    def update_slots(self, slots):
        """Replace the static slot table (list of {slot, data} dicts) at runtime."""
        if not isinstance(slots, list):
            raise ValueError("slots must be a list")
        self.slots = slots

    def set_dynamic_pending(self, slot_id, data):
        """Queue one frame for the dynamic minislot `slot_id`; it goes out in that minislot of the next cycle."""
        slot_id = int(slot_id)
        data = bytes(data)
        if slot_id not in self.dynamic_slots:
            raise ValueError(f"dynamic slot {slot_id} is not configured")
        if len(data) > 8:
            raise ValueError("dynamic frame data must be at most 8 bytes")
        with self._pending_lock:
            self._pending[slot_id] = data

    def pending_dynamic(self):
        with self._pending_lock:
            return {k: v.hex() for k, v in self._pending.items()}

    def start(self):
        self._start(self._loop)

    def _loop(self):
        """Static then dynamic segment on absolute deadlines: event e of cycle n is due at
        start + n*cycle + offset(e), so the period does not drift with send time."""
        ordered = sorted(self.slots, key=lambda x: x["slot"])
        gap = self.static_ms / 1000.0 / max(len(ordered), 1)
        events = [(k * gap, "static", slot) for k, slot in enumerate(ordered)]
        active_dyn = self.dynamic_slots if self.max_dynamic_slots is None else \
            self.dynamic_slots[:self.max_dynamic_slots]
        events += [((self.static_ms + k * self.minislot_ms) / 1000.0, "dynamic", sid)
                   for k, sid in enumerate(active_dyn)]
        start = time.monotonic()
        n = 0
        while self._running:
            for offset, kind, item in events:
                due = start + n * self.cycle_ms / 1000.0 + offset
                wait = due - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                if not self._running:
                    break
                if kind == "static":
                    self._sock.send(can_io.encode(FLEXRAY_BASE + item["slot"], item["data"]))
                else:
                    with self._pending_lock:
                        data = self._pending.pop(item, None)
                    if data is None:
                        self.dynamic_skipped += 1
                    else:
                        self._sock.send(can_io.encode(FLEXRAY_DYN_BASE + item, data))
                        self.dynamic_frames += 1
            n += 1
            self.cycles += 1
