"""Network management: AUTOSAR NM state machine (node-local view).

States per AUTOSAR NM specification:
  Bus-Sleep          → (wake trigger / network request) → Repeat Message
  Repeat Message     → (repeat-message timer expires)   → Normal Operation
  Normal Operation   → (all nodes release, ready-sleep) → Ready Sleep
  Ready Sleep        → (wait-bus-sleep timer expires)   → Bus-Sleep
  Ready Sleep / NO   → (any node requests bus)          → Normal Operation

Each node transmits NM PDUs every cycle while not in Bus-Sleep.
NM PDU layout (8 bytes):
  byte 0: Source Node ID
  byte 1: CBV (Control Bit Vector): bit4=RMR (Repeat Message Request), bit3=AWI (Active Wakeup)
  bytes 2-7: User data / NM Vote (unused, zeroed)

NM message ID: NM_BASE + node_nm_id (default 0x500 + nm_id).
"""
import threading
import time
from typing import Callable, Dict, Optional

from opensdv.core import can_io

NM_BASE = 0x500

# Node-local NM states
BUS_SLEEP         = "bus-sleep"
REPEAT_MESSAGE    = "repeat-message"
NORMAL_OPERATION  = "normal-operation"
READY_SLEEP       = "ready-sleep"

# Legacy alias used by older code / tests
AWAKE = NORMAL_OPERATION

# Network-level (multi-node) state returned by NetworkManagement.state
NETWORK_AWAKE = "network-awake"

# CBV bit masks (byte 1 of NM PDU)
CBV_RMR = 0x10   # Repeat Message Request
CBV_AWI = 0x08   # Active Wakeup Indication


class NmNode:
    """State machine for a single NM node.

    Parameters
    ----------
    nm_id : int
        Node's NM identifier (NM PDU arbitration ID = NM_BASE + nm_id).
    repeat_message_time_ms : int
        How long to stay in Repeat Message state after waking (default 1000 ms).
    nm_timeout_ms : int
        NM message receive timeout before entering Ready Sleep (default 1500 ms).
    wait_bus_sleep_time_ms : int
        How long to stay in Ready Sleep before Bus-Sleep (default 200 ms).
    cycle_ms : int
        NM PDU transmission period (default 20 ms).
    """

    def __init__(self, nm_id: int, *,
                 repeat_message_time_ms: int = 1000,
                 nm_timeout_ms: int = 1500,
                 wait_bus_sleep_time_ms: int = 200,
                 cycle_ms: int = 20):
        self.nm_id = nm_id
        self._repeat_time = repeat_message_time_ms / 1000.0
        self._nm_timeout = nm_timeout_ms / 1000.0
        self._wait_sleep = wait_bus_sleep_time_ms / 1000.0
        self._cycle = cycle_ms / 1000.0

        self._state = BUS_SLEEP
        self._state_since: float = 0.0
        self._network_requested: bool = False
        self._active_wakeup: bool = False
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    def request_network(self, active_wakeup: bool = False):
        """Request the bus (triggers transition from Bus-Sleep → Repeat Message)."""
        with self._lock:
            self._network_requested = True
            if active_wakeup:
                self._active_wakeup = True
            if self._state == BUS_SLEEP:
                self._enter(REPEAT_MESSAGE)

    def release_network(self):
        """Release the bus (node is ready to sleep)."""
        with self._lock:
            self._network_requested = False

    def receive_rmr(self):
        """Called when an NM PDU with RMR bit arrives from another node.

        Forces a transition to Repeat Message state if not already there or in Bus-Sleep.
        """
        with self._lock:
            if self._state in (NORMAL_OPERATION, READY_SLEEP):
                self._enter(REPEAT_MESSAGE)

    def tick(self, now: float) -> str:
        """Advance the state machine. Returns the current state after the tick."""
        with self._lock:
            return self._tick(now)

    def cbv(self) -> int:
        """Return the CBV byte for the outgoing NM PDU."""
        with self._lock:
            return self._cbv_locked()

    def _cbv_locked(self) -> int:
        """Return CBV — caller must already hold self._lock."""
        v = 0
        if self._state == REPEAT_MESSAGE:
            v |= CBV_RMR
        if self._active_wakeup:
            v |= CBV_AWI
        return v

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "nm_id": self.nm_id,
                "state": self._state,
                "network_requested": self._network_requested,
                "wants_bus": self._network_requested,  # API compat alias
                "cbv": self._cbv_locked(),
            }

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _enter(self, new_state: str):
        self._state = new_state
        self._state_since = time.monotonic()
        if new_state != REPEAT_MESSAGE:
            self._active_wakeup = False

    def _tick(self, now: float) -> str:
        elapsed = now - self._state_since

        if self._state == REPEAT_MESSAGE:
            if elapsed >= self._repeat_time:
                self._enter(NORMAL_OPERATION if self._network_requested else READY_SLEEP)

        elif self._state == NORMAL_OPERATION:
            if not self._network_requested:
                self._enter(READY_SLEEP)

        elif self._state == READY_SLEEP:
            if self._network_requested:
                self._enter(NORMAL_OPERATION)
            elif elapsed >= self._wait_sleep:
                self._enter(BUS_SLEEP)

        # BUS_SLEEP: only request_network() wakes us
        return self._state


class NetworkManagement:
    """Multi-node NM coordinator for openSDV virtual bus.

    Runs all node state machines in one background thread and transmits NM PDUs.

    Parameters
    ----------
    channel : str
        SocketCAN channel name (e.g. "vcan0").
    nodes : dict
        {node_name: nm_id} — node names and their NM IDs.
    cycle_ms : int
        NM PDU cycle time in milliseconds (default 20 ms).
    repeat_message_time_ms : int
        Repeat Message state duration (default 1000 ms).
    wait_bus_sleep_time_ms : int
        Ready Sleep → Bus-Sleep transition delay (default 200 ms).
    sleep_timeout_ms : int
        Legacy alias for wait_bus_sleep_time_ms (kept for backwards compatibility).
    """

    def __init__(self, channel: str, nodes: Dict[str, int], *,
                 cycle_ms: int = 20,
                 repeat_message_time_ms: int = 1000,
                 wait_bus_sleep_time_ms: int = 200,
                 sleep_timeout_ms: Optional[int] = None):
        self.channel = channel
        self._cycle = cycle_ms / 1000.0
        wait_ms = sleep_timeout_ms if sleep_timeout_ms is not None else wait_bus_sleep_time_ms
        self._nm_nodes: Dict[str, NmNode] = {
            name: NmNode(nm_id,
                         repeat_message_time_ms=repeat_message_time_ms,
                         wait_bus_sleep_time_ms=wait_ms,
                         cycle_ms=cycle_ms)
            for name, nm_id in nodes.items()
        }
        self._running = False
        self._sock = None
        self.sent = 0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self):
        # Wake all nodes on start (matches legacy behaviour)
        for node in self._nm_nodes.values():
            node.request_network()
        self._sock = can_io.open_socket(self.channel, recv_own=False, timeout=0.01)
        self._running = True
        threading.Thread(target=self._loop, daemon=True, name="nm").start()

    def stop(self):
        self._running = False
        time.sleep(self._cycle * 2)
        if self._sock:
            self._sock.close()
            self._sock = None

    # ------------------------------------------------------------------
    # Control API (legacy names kept)
    # ------------------------------------------------------------------

    def request_sleep(self, node: str):
        """Release network request for a node (begin sleep path)."""
        self._nm_nodes[node].release_network()

    def request_bus(self, node: str):
        """Request network for a node (wake if sleeping)."""
        self._nm_nodes[node].request_network()

    def wake(self, node: str, active: bool = True):
        """Wake a node with optional Active Wakeup indication."""
        self._nm_nodes[node].request_network(active_wakeup=active)

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def state(self) -> str:
        """Network-level state: 'network-awake' if any node is not in Bus-Sleep."""
        states = {n.state for n in self._nm_nodes.values()}
        if states == {BUS_SLEEP}:
            return "bus-sleep"
        if any(s == READY_SLEEP for s in states) and all(s in (READY_SLEEP, BUS_SLEEP) for s in states):
            return "ready-sleep"
        return "network-awake"

    def state_code(self) -> int:
        return {"network-awake": 0x01, "ready-sleep": 0x02, "bus-sleep": 0x00}[self.state]

    def node_state(self, name: str) -> str:
        return self._nm_nodes[name].state

    @property
    def nodes(self) -> Dict[str, "NmNode"]:
        """Public read-only view of the node map (name → NmNode)."""
        return self._nm_nodes

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "state": self.state,
                "nodes": {name: node.snapshot() for name, node in self._nm_nodes.items()},
                "sent": self.sent,
            }

    # ------------------------------------------------------------------
    # Background loop
    # ------------------------------------------------------------------

    def _loop(self):
        while self._running:
            now = time.monotonic()
            for name, node in self._nm_nodes.items():
                st = node.tick(now)
                if st != BUS_SLEEP and self._sock:
                    cbv = node.cbv()
                    pdu = bytes([node.nm_id & 0xFF, cbv, 0, 0, 0, 0, 0, 0])
                    try:
                        self._sock.send(can_io.encode(NM_BASE + node.nm_id, pdu))
                        with self._lock:
                            self.sent += 1
                    except OSError:
                        pass
            time.sleep(self._cycle)
