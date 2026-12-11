"""CAPL-style event API for node scripts.

A script imports these names and decorates handlers:

    from opensdv.scripting.api import on_message, on_signal, on_timer, on_start, on_stop
    from opensdv.scripting.api import output, output_signal, sysvar_get, sysvar_set, set_timer, cancel_timer

    @on_message(0x123)
    def engine(frame):
        sysvar_set("engine_seen", frame.time)

    @on_signal("RPM", lambda v: v > 6000)
    def overrev(value):
        output(0x7F0, "01")

    @on_timer(100)
    def heartbeat():
        output_signal("Heartbeat", {"Alive": 1})

Handlers only run inside the script runner (opensdv.scripting.runner). Outside it, the output and
sysvar helpers raise, so a script cannot accidentally run as plain Python.
"""
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class Frame:
    id: int
    data: bytes
    time: float
    channel: str
    name: Optional[str] = None      # DBC message name, if the ID is in a loaded database
    signals: dict = field(default_factory=dict)  # decoded physical values, if a DBC matched


@dataclass
class Timer:
    name: str
    period: float
    fn: Callable
    one_shot: bool = False
    due: float = 0.0
    active: bool = True


class Registry:
    """Handlers registered by the script. The runner reads these after the script is loaded."""

    def __init__(self):
        self.messages = []        # (ident, fn)
        self.message_star = []    # fn  — on message *
        self.signals = []         # (name, predicate, fn, on_change)
        self.timers = []          # Timer
        self.starts = []
        self.prestarts = []
        self.stops = []
        self.prestops = []
        self.stop_measurements = []
        self.keys = []            # (key_spec, fn)  key_spec: single char or None for wildcard
        self.error_passives = []  # fn() — called when node enters error-passive state
        self.bus_offs = []        # fn() — called when node enters bus-off state
        self.chip_states = []     # fn(state) — called on any error-state transition
        self.lock = threading.Lock()


REGISTRY = Registry()
_backend = None  # set by the runner: object with send, encode_signals, sysvar_get, sysvar_set, log


def _bind(backend):
    global _backend
    _backend = backend


def _require_runner():
    if _backend is None:
        raise RuntimeError("this helper only works inside the script runner (opensdv.scripting.runner)")
    return _backend


def on_message(ident):
    """Handler for a frame. `ident` is a CAN ID (int) or a DBC message name (str)."""
    def deco(fn):
        REGISTRY.messages.append((ident, fn))
        return fn
    return deco


def on_signal(name, predicate=None, on_change=False):
    """Handler for a decoded signal. Runs on each update of the signal that satisfies `predicate`.
    With on_change=True it runs only when the value differs from the previous update."""
    def deco(fn):
        REGISTRY.signals.append((name, predicate, fn, on_change))
        return fn
    return deco


def on_timer(period_ms, one_shot=False):
    """Cyclic (or one-shot) timer, armed when the script starts."""
    def deco(fn):
        REGISTRY.timers.append(Timer(fn.__name__, period_ms / 1000.0, fn, one_shot))
        return fn
    return deco


def on_start(fn):
    REGISTRY.starts.append(fn)
    return fn


def on_prestart(fn):
    REGISTRY.prestarts.append(fn)
    return fn


def on_stop(fn):
    REGISTRY.stops.append(fn)
    return fn


def on_prestop(fn):
    REGISTRY.prestops.append(fn)
    return fn


def on_stop_measurement(fn):
    REGISTRY.stop_measurements.append(fn)
    return fn


def on_message_star(fn):
    """Register a wildcard message handler: fires for every incoming frame."""
    REGISTRY.message_star.append(fn)
    return fn


def on_key(key_spec):
    """Register a key-press handler. key_spec is a single character or None for any key."""
    def deco(fn):
        REGISTRY.keys.append((key_spec, fn))
        return fn
    return deco


def on_errorPassive(fn):
    """Called when the CAN node transitions into error-passive state (TEC or REC >= 128)."""
    REGISTRY.error_passives.append(fn)
    return fn


def on_busOff(fn):
    """Called when the CAN node enters bus-off state (TEC >= 256)."""
    REGISTRY.bus_offs.append(fn)
    return fn


def on_chipState(fn):
    """Called on any CAN error-state transition; receives the new state string
    ('error-active', 'error-passive', 'bus-off')."""
    REGISTRY.chip_states.append(fn)
    return fn


def set_timer(name, period_ms, fn, one_shot=False):
    """Arm a timer at run time. Replaces an existing timer with the same name."""
    import time
    with REGISTRY.lock:
        REGISTRY.timers = [t for t in REGISTRY.timers if t.name != name]
        REGISTRY.timers.append(Timer(name, period_ms / 1000.0, fn, one_shot, due=time.monotonic() + period_ms / 1000.0))


def cancel_timer(name):
    with REGISTRY.lock:
        for t in REGISTRY.timers:
            if t.name == name:
                t.active = False


def output(can_id, data_hex):
    """Transmit one frame on the script's channel."""
    _require_runner().send(int(can_id), data_hex)


def output_signal(message_name, values):
    """Encode a DBC message from physical signal values and transmit it."""
    backend = _require_runner()
    backend.send(backend.message_id(message_name), backend.encode(message_name, values).hex())


def sysvar_get(name, default=None):
    """Read a system variable shared with the platform and other scripts."""
    return _require_runner().sysvar_get(name, default)


def sysvar_set(name, value):
    _require_runner().sysvar_set(name, value)


def log(message):
    _require_runner().log(str(message))
