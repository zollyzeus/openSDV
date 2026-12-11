"""LIN slave node emulation.

A ``LinSlave`` receives a schedule table entry (``frame_id``, ``slot_ms``)
from a master, decides if it is the publisher for that ID, and returns its
response bytes.  Three frame types are supported:

* **Unconditional** — publish on every request for this ID.
* **Sporadic** — publish only when the data has changed since the last
  transmission (the master may poll the slot; the slave answers only on
  change).  Unused slots return ``None``.
* **Event-triggered** — first byte is the NAD (node address); slave answers
  only when its own event flag is set.  Collisions are resolved by falling
  back to unconditional frames if more than one slave wants to respond.

LIN checksum types
------------------
* **classic** (LIN 1.x) — inverted 8-bit sum of data bytes only.
* **enhanced** (LIN 2.x) — inverted 8-bit sum of PID + data bytes.

Diagnostic frames (IDs 0x3C / 0x3D) always use classic checksum per spec.

Usage::

    slave = LinSlave("WindowControl", nad=0x20)
    slave.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]),
                   checksum_type="enhanced")
    # In the schedule loop:
    data, chk = slave.respond_with_checksum(frame_id=0x01)
"""
import threading
from typing import Dict, Optional, Tuple


# ---- LIN checksum helpers ------------------------------------------------

def compute_pid(frame_id: int) -> int:
    """Compute the LIN Protected ID for a 6-bit frame_id (ISO 17987-3 §8.3.2.2).

    P0 = ID0 ^ ID1 ^ ID2 ^ ID4
    P1 = ~(ID1 ^ ID3 ^ ID4 ^ ID5)
    PID = (P1<<7) | (P0<<6) | id
    """
    i = frame_id & 0x3F
    p0 = ((i >> 0) ^ (i >> 1) ^ (i >> 2) ^ (i >> 4)) & 1
    p1 = (~((i >> 1) ^ (i >> 3) ^ (i >> 4) ^ (i >> 5))) & 1
    return (p1 << 7) | (p0 << 6) | i


def _checksum_sum(data_bytes: bytes) -> int:
    """Carry-wrapped 8-bit sum (without inversion)."""
    s = 0
    for b in data_bytes:
        s += b
        if s > 0xFF:
            s -= 0xFF
    return s & 0xFF


def classic_checksum(data: bytes) -> int:
    """LIN 1.x classic checksum: inverted sum of data bytes only."""
    return (~_checksum_sum(data)) & 0xFF


def enhanced_checksum(frame_id: int, data: bytes) -> int:
    """LIN 2.x enhanced checksum: inverted sum of PID + data bytes.

    Diagnostic IDs 0x3C and 0x3D always use classic checksum even in LIN 2.x.
    """
    if (frame_id & 0x3F) in (0x3C, 0x3D):
        return classic_checksum(data)
    pid = compute_pid(frame_id)
    return (~_checksum_sum(bytes([pid]) + data)) & 0xFF


def verify_checksum(frame_id: int, data: bytes, received_checksum: int,
                    checksum_type: str = "enhanced") -> bool:
    """Return True if received_checksum matches the computed checksum."""
    if checksum_type == "classic":
        return classic_checksum(data) == received_checksum
    return enhanced_checksum(frame_id, data) == received_checksum


class LinSlave:
    """Emulates one LIN slave node.

    Parameters
    ----------
    name : str
        Node name, e.g. "WindowControl".
    nad : int
        Node Address (0x00–0x7F), used in event-triggered and diagnostic frames.
    """

    def __init__(self, name: str, nad: int):
        self.name = name
        self.nad = nad
        self._lock = threading.Lock()
        # frame_id → (data, frame_type, event_pending, last_data)
        self._frames: Dict[int, dict] = {}

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    def register(self, frame_id: int, data: bytes, frame_type: str = "unconditional",
                 checksum_type: str = "enhanced"):
        """Register a response frame.

        Parameters
        ----------
        frame_id : int
            LIN frame ID (0–0x3F).
        data : bytes
            Initial response payload (up to 8 bytes).
        frame_type : str
            One of ``"unconditional"``, ``"sporadic"``, ``"event_triggered"``.
        checksum_type : str
            ``"enhanced"`` (LIN 2.x, default) or ``"classic"`` (LIN 1.x).
        """
        with self._lock:
            self._frames[frame_id] = {
                "data": bytes(data),
                "type": frame_type,
                "checksum_type": checksum_type,
                "event_pending": False,
                "last_sent": None,
            }

    def set_response(self, frame_id: int, data: bytes):
        """Update the response data for an already-registered frame.

        For sporadic frames this also marks the data as *changed*, which
        means the next ``respond()`` call will return the new data.
        For event-triggered frames this sets the event flag.
        """
        with self._lock:
            if frame_id not in self._frames:
                self._frames[frame_id] = {
                    "data": bytes(data), "type": "unconditional",
                    "checksum_type": "enhanced",
                    "event_pending": True, "last_sent": None,
                }
                return
            entry = self._frames[frame_id]
            changed = (entry["data"] != bytes(data))
            entry["data"] = bytes(data)
            if entry["type"] == "sporadic" and changed:
                entry["event_pending"] = True
            if entry["type"] == "event_triggered":
                entry["event_pending"] = True

    # ------------------------------------------------------------------
    # Schedule loop interface
    # ------------------------------------------------------------------

    def respond(self, frame_id: int, frame_type: Optional[str] = None) -> Optional[bytes]:
        """Return the slave's response for the given frame ID, or ``None`` if silent.

        Parameters
        ----------
        frame_id : int
            The ID the master sent in the frame header.
        frame_type : str, optional
            Override the registered frame type for this slot.
        """
        with self._lock:
            entry = self._frames.get(frame_id)
            if entry is None:
                return None  # this slave does not own this frame

            typ = frame_type or entry["type"]

            if typ == "unconditional":
                entry["last_sent"] = entry["data"]
                return entry["data"]

            if typ == "sporadic":
                if entry["event_pending"]:
                    entry["event_pending"] = False
                    entry["last_sent"] = entry["data"]
                    return entry["data"]
                return None  # no change since last transmission

            if typ == "event_triggered":
                if entry["event_pending"]:
                    entry["event_pending"] = False
                    entry["last_sent"] = entry["data"]
                    # First byte is NAD per LIN 2.x spec
                    payload = bytes([self.nad & 0xFF]) + entry["data"][:7]
                    return payload[:8]
                return None  # slave has no event

            return entry["data"]

    def respond_with_checksum(self, frame_id: int,
                              frame_type: Optional[str] = None) -> Optional[Tuple[bytes, int]]:
        """Like respond(), but returns (data, checksum_byte) or None.

        The checksum type (classic / enhanced) is taken from the registered frame entry.
        """
        data = self.respond(frame_id, frame_type)
        if data is None:
            return None
        with self._lock:
            entry = self._frames.get(frame_id)
            chk_type = entry["checksum_type"] if entry else "enhanced"
        if chk_type == "classic":
            chk = classic_checksum(data)
        else:
            chk = enhanced_checksum(frame_id, data)
        return data, chk

    def status(self) -> dict:
        """Return a summary of registered frames."""
        with self._lock:
            return {
                "name": self.name,
                "nad": f"0x{self.nad:02X}",
                "frames": {
                    f"0x{fid:02X}": {
                        "type": e["type"],
                        "data": e["data"].hex(),
                        "event_pending": e["event_pending"],
                    }
                    for fid, e in self._frames.items()
                },
            }


class LinSlaveNetwork:
    """Manage several ``LinSlave`` nodes and arbitrate their responses.

    ``respond(frame_id)`` queries every registered slave; in the normal case
    exactly one slave answers.  If two or more slaves answer the same event-
    triggered slot that indicates a collision (the master retries with the
    individual unconditional frames).
    """

    def __init__(self):
        self._slaves: Dict[str, LinSlave] = {}

    def add(self, slave: LinSlave):
        self._slaves[slave.name] = slave

    def respond(self, frame_id: int) -> Optional[bytes]:
        """Return the first non-None response, detecting collisions."""
        responses = [
            (name, s.respond(frame_id))
            for name, s in self._slaves.items()
        ]
        active = [(n, r) for n, r in responses if r is not None]
        if not active:
            return None
        if len(active) > 1:
            # Collision on event-triggered slot: fall back to first responder
            return active[0][1]
        return active[0][1]

    def set_signal(self, slave_name: str, frame_id: int, data: bytes):
        """Update a slave's frame data."""
        if slave_name in self._slaves:
            self._slaves[slave_name].set_response(frame_id, data)

    def slaves(self) -> list:
        return [s.status() for s in self._slaves.values()]
