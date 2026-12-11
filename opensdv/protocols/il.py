"""AUTOSAR Interaction Layer (IL) — cyclic, on-write, on-change and mixed transmission modes.

Each ILMessage owns one DBC message and implements the AUTOSAR IL transmission modes:
  cyclic      — transmit every period_ms (I_Direct, Triggered)
  on_write    — transmit whenever set_signal() is called (I_Direct only)
  on_change   — transmit only when a signal value changes
  mixed       — cyclic baseline + extra burst on change (n_fast fast cycles then back to slow)

Also provides:
  init values     — signals start at their declared init value or 0
  SNA handling    — a signal can be "not available"; SNA value is sent instead of the physical value
  timeout supervision — TX: flag if no frame sent within deadline; RX: flag if no frame received

Usage::

    from opensdv.protocols.il import ILNode

    il = ILNode("vcan0", dbc_messages, channel_name="vcan0")
    il.start()
    il.set_signal("EngineStatus", "RPM", 3000)
    il.get_signal("VehicleData", "Speed")
    il.stop()
"""
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional


# ---------------------------------------------------------------------------
# Transmission modes
# ---------------------------------------------------------------------------

CYCLIC = "cyclic"       # transmit every period_ms regardless
ON_WRITE = "on_write"   # transmit once when set_signal is called
ON_CHANGE = "on_change" # transmit only when signal value changes from previous TX
MIXED = "mixed"         # cyclic baseline, plus fast bursts on change


@dataclass
class ILSignal:
    name: str
    init_value: float = 0.0
    sna_value: Optional[float] = None
    _value: float = field(default=0.0, repr=False)
    _sna: bool = field(default=False, repr=False)

    def __post_init__(self):
        self._value = float(self.init_value)

    def set(self, value):
        self._value = float(value)
        self._sna = False

    def set_sna(self):
        self._sna = True

    def get(self):
        if self._sna and self.sna_value is not None:
            return float(self.sna_value)
        return self._value


@dataclass
class ILMessage:
    """One CAN message managed by the IL."""
    name: str
    can_id: int
    dlc: int
    period_ms: float = 100.0
    mode: str = CYCLIC
    fast_cycles: int = 3        # mixed mode: how many fast cycles after a change
    fast_period_ms: float = 10.0
    tx_timeout_ms: Optional[float] = None  # TX timeout; None = no supervision
    rx_timeout_ms: Optional[float] = None  # RX timeout; None = no supervision
    signals: Dict[str, ILSignal] = field(default_factory=dict)

    # Internal runtime state
    _last_tx: float = field(default=0.0, repr=False)
    _last_rx: float = field(default=0.0, repr=False)
    _prev_values: Dict[str, float] = field(default_factory=dict, repr=False)
    _pending_write: bool = field(default=False, repr=False)
    _fast_remaining: int = field(default=0, repr=False)
    _tx_timeout_flag: bool = field(default=False, repr=False)
    _rx_timeout_flag: bool = field(default=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self):
        for sig in self.signals.values():
            self._prev_values[sig.name] = sig.get()

    def _changed(self):
        return any(self.signals[n].get() != self._prev_values.get(n) for n in self.signals)

    def _commit(self):
        for n, sig in self.signals.items():
            self._prev_values[n] = sig.get()


class ILNode:
    """Interaction Layer node: manages a set of ILMessages on one channel.

    encode_fn(can_id, signals_dict) → bytes: encodes signals to CAN frame data.
    send_fn(can_id, data: bytes): transmits a CAN frame.
    """

    def __init__(self, channel: str,
                 messages: Dict[str, ILMessage],
                 encode_fn: Callable = None,
                 send_fn: Callable = None,
                 tick_ms: float = 1.0):
        self.channel = channel
        self.messages = messages  # {name: ILMessage}
        self._encode = encode_fn  # (can_id, {name: value}) -> bytes
        self._send = send_fn      # (can_id, data_bytes)
        self._tick = tick_ms / 1000.0
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._rx_cbs: list = []   # (can_id, callback(can_id, data))
        self._lock = threading.Lock()

    def start(self):
        if self._running:
            return
        t0 = time.monotonic()
        for msg in self.messages.values():
            msg._last_tx = t0
            msg._last_rx = t0
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name=f"il_{self.channel}")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=0.5)

    def set_signal(self, message_name: str, signal_name: str, value: float):
        msg = self.messages.get(message_name)
        if msg is None:
            return
        with msg._lock:
            sig = msg.signals.get(signal_name)
            if sig is None:
                return
            sig.set(value)
            if msg.mode == ON_WRITE:
                msg._pending_write = True
            elif msg.mode == MIXED and msg._changed():
                msg._fast_remaining = msg.fast_cycles

    def set_sna(self, message_name: str, signal_name: str):
        msg = self.messages.get(message_name)
        if msg is None:
            return
        with msg._lock:
            sig = msg.signals.get(signal_name)
            if sig is not None:
                sig.set_sna()

    def get_signal(self, message_name: str, signal_name: str) -> Optional[float]:
        msg = self.messages.get(message_name)
        if msg is None:
            return None
        sig = msg.signals.get(signal_name)
        return sig.get() if sig is not None else None

    def on_rx(self, can_id: int, callback):
        self._rx_cbs.append((can_id, callback))

    def notify_rx(self, can_id: int, data: bytes):
        now = time.monotonic()
        for msg in self.messages.values():
            if msg.can_id == can_id:
                with msg._lock:
                    msg._last_rx = now
                    msg._rx_timeout_flag = False
        for mid, cb in self._rx_cbs:
            if mid == can_id:
                cb(can_id, data)

    def tx_timeout_flags(self) -> Dict[str, bool]:
        return {name: msg._tx_timeout_flag for name, msg in self.messages.items()}

    def rx_timeout_flags(self) -> Dict[str, bool]:
        return {name: msg._rx_timeout_flag for name, msg in self.messages.items()}

    def _tx(self, msg: ILMessage):
        if self._send is None:
            return
        values = {name: sig.get() for name, sig in msg.signals.items()}
        if self._encode is not None:
            data = self._encode(msg.can_id, values)
        else:
            data = b"\x00" * msg.dlc
        self._send(msg.can_id, data)
        msg._last_tx = time.monotonic()
        msg._commit()
        msg._pending_write = False

    def _loop(self):
        while self._running:
            now = time.monotonic()
            for msg in self.messages.values():
                with msg._lock:
                    self._tick_message(msg, now)
            time.sleep(self._tick)

    def _tick_message(self, msg: ILMessage, now: float):
        period = msg.period_ms / 1000.0
        fast_period = msg.fast_period_ms / 1000.0

        # Timeout supervision
        if msg.tx_timeout_ms is not None:
            if now - msg._last_tx > msg.tx_timeout_ms / 1000.0:
                msg._tx_timeout_flag = True
        if msg.rx_timeout_ms is not None:
            if now - msg._last_rx > msg.rx_timeout_ms / 1000.0:
                msg._rx_timeout_flag = True

        # Transmission
        if msg.mode == CYCLIC:
            if now - msg._last_tx >= period:
                self._tx(msg)

        elif msg.mode == ON_WRITE:
            if msg._pending_write:
                self._tx(msg)

        elif msg.mode == ON_CHANGE:
            if msg._changed():
                self._tx(msg)

        elif msg.mode == MIXED:
            if msg._fast_remaining > 0:
                if now - msg._last_tx >= fast_period:
                    self._tx(msg)
                    msg._fast_remaining -= 1
            else:
                if now - msg._last_tx >= period:
                    self._tx(msg)


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------

def il_message_from_dbc(dbc_message, mode=CYCLIC, period_ms=100.0, **kwargs) -> ILMessage:
    """Build an ILMessage from a cantools DBC message object."""
    signals = {
        s.name: ILSignal(name=s.name, init_value=float(s.initial or 0))
        for s in dbc_message.signals.values()
    }
    return ILMessage(
        name=dbc_message.name,
        can_id=dbc_message.id,
        dlc=dbc_message.dlc,
        period_ms=float(period_ms),
        mode=mode,
        signals=signals,
        **kwargs
    )


def il_node_from_dbc(channel: str, dbc_messages, tx_message_configs: dict,
                     encode_fn=None, send_fn=None) -> ILNode:
    """Build an ILNode from a {name: DBC Message} dict and a config dict.

    tx_message_configs = {
        "EngineStatus": {"mode": "cyclic", "period_ms": 20},
        "VehicleData":  {"mode": "mixed",  "period_ms": 100, "fast_period_ms": 10, "fast_cycles": 5},
    }
    """
    messages = {}
    for name, cfg in tx_message_configs.items():
        dbc_msg = dbc_messages.get(name)
        if dbc_msg is None:
            continue
        mode = cfg.get("mode", CYCLIC)
        messages[name] = il_message_from_dbc(
            dbc_msg, mode=mode,
            period_ms=cfg.get("period_ms", 100.0),
            fast_cycles=cfg.get("fast_cycles", 3),
            fast_period_ms=cfg.get("fast_period_ms", 10.0),
            tx_timeout_ms=cfg.get("tx_timeout_ms"),
            rx_timeout_ms=cfg.get("rx_timeout_ms"),
        )
    return ILNode(channel, messages, encode_fn=encode_fn, send_fn=send_fn)
