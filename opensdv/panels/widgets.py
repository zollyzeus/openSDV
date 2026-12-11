"""Panel widgets: LED, LCD, bar, graph, button, track bar.

Each widget has a binding to a signal or sysvar. The binding defines how the widget's
value is read from or written to the bus/sysvar store. Widgets are serializable to JSON
for the project/config model.

Widget types (mirror CANoe Panel Designer):
  led       — boolean indicator (on/off with configurable colors)
  lcd       — numeric or text display
  bar       — horizontal/vertical progress bar with min/max scale
  graph     — time-series graph (holds a rolling buffer of samples)
  button    — momentary push button (writes a value on press/release)
  trackbar  — slider that writes a continuous value

A binding targets either a signal ("signal", message_name, signal_name) or
a sysvar ("sysvar", namespace, name). The panel runtime resolves the binding
to a getter/setter pair against the live sysvar store.
"""
from __future__ import annotations
import collections
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Binding
# ---------------------------------------------------------------------------

@dataclass
class Binding:
    kind: str           # "signal" | "sysvar"
    target: str         # signal: "MessageName.SignalName", sysvar: "ns::name" or plain "name"
    scale: float = 1.0  # physical = raw * scale + offset
    offset: float = 0.0
    read_only: bool = False

    def to_dict(self):
        return {"kind": self.kind, "target": self.target,
                "scale": self.scale, "offset": self.offset,
                "read_only": self.read_only}

    @classmethod
    def from_dict(cls, d):
        return cls(kind=d["kind"], target=d["target"],
                   scale=float(d.get("scale", 1.0)),
                   offset=float(d.get("offset", 0.0)),
                   read_only=bool(d.get("read_only", False)))


# ---------------------------------------------------------------------------
# Base widget
# ---------------------------------------------------------------------------

class Widget:
    KIND = "base"

    def __init__(self, name: str, label: str = "", binding: Optional[Binding] = None):
        self.name = name
        self.label = label or name
        self.binding = binding
        self._value: Any = None
        self._listeners: list = []

    def on_change(self, fn: Callable):
        self._listeners.append(fn)

    def _notify(self, value):
        for fn in self._listeners:
            try:
                fn(value)
            except Exception:
                pass

    def set_value(self, value):
        self._value = value
        self._notify(value)

    def get_value(self):
        return self._value

    def to_dict(self):
        d = {"kind": self.KIND, "name": self.name, "label": self.label}
        if self.binding:
            d["binding"] = self.binding.to_dict()
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding)


# ---------------------------------------------------------------------------
# LED
# ---------------------------------------------------------------------------

class LED(Widget):
    KIND = "led"

    def __init__(self, name, label="", binding=None,
                 color_on="#00cc44", color_off="#444444", threshold=0.5):
        super().__init__(name, label, binding)
        self.color_on = color_on
        self.color_off = color_off
        self.threshold = threshold
        self._value = False

    def is_on(self):
        return bool(self._value)

    def to_dict(self):
        d = super().to_dict()
        d.update(color_on=self.color_on, color_off=self.color_off, threshold=self.threshold)
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding,
                   color_on=d.get("color_on", "#00cc44"),
                   color_off=d.get("color_off", "#444444"),
                   threshold=float(d.get("threshold", 0.5)))


# ---------------------------------------------------------------------------
# LCD
# ---------------------------------------------------------------------------

class LCD(Widget):
    KIND = "lcd"

    def __init__(self, name, label="", binding=None, format_str="{:.2f}", unit=""):
        super().__init__(name, label, binding)
        self.format_str = format_str
        self.unit = unit
        self._value = 0.0

    def display_text(self):
        try:
            return self.format_str.format(self._value) + (f" {self.unit}" if self.unit else "")
        except (ValueError, TypeError):
            return str(self._value)

    def to_dict(self):
        d = super().to_dict()
        d.update(format_str=self.format_str, unit=self.unit)
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding,
                   format_str=d.get("format_str", "{:.2f}"), unit=d.get("unit", ""))


# ---------------------------------------------------------------------------
# Bar
# ---------------------------------------------------------------------------

class Bar(Widget):
    KIND = "bar"

    def __init__(self, name, label="", binding=None, min_val=0.0, max_val=100.0,
                 orientation="horizontal"):
        super().__init__(name, label, binding)
        self.min_val = min_val
        self.max_val = max_val
        self.orientation = orientation
        self._value = 0.0

    def fraction(self):
        span = self.max_val - self.min_val
        if span == 0:
            return 0.0
        return max(0.0, min(1.0, (float(self._value) - self.min_val) / span))

    def to_dict(self):
        d = super().to_dict()
        d.update(min_val=self.min_val, max_val=self.max_val, orientation=self.orientation)
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding,
                   min_val=float(d.get("min_val", 0.0)), max_val=float(d.get("max_val", 100.0)),
                   orientation=d.get("orientation", "horizontal"))


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

class Graph(Widget):
    KIND = "graph"

    def __init__(self, name, label="", binding=None, max_samples=500,
                 min_val=None, max_val=None, color="#2196f3"):
        super().__init__(name, label, binding)
        self.max_samples = max_samples
        self.min_val = min_val
        self.max_val = max_val
        self.color = color
        self._samples: Deque[Tuple[float, float]] = collections.deque(maxlen=max_samples)
        self._t0 = time.monotonic()

    def push(self, value):
        t = time.monotonic() - self._t0
        self._samples.append((t, float(value)))
        self._value = value
        self._notify(value)

    def set_value(self, value):
        self.push(value)

    def samples(self) -> list:
        return list(self._samples)

    def to_dict(self):
        d = super().to_dict()
        d.update(max_samples=self.max_samples, color=self.color)
        if self.min_val is not None:
            d["min_val"] = self.min_val
        if self.max_val is not None:
            d["max_val"] = self.max_val
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding,
                   max_samples=int(d.get("max_samples", 500)),
                   min_val=d.get("min_val"), max_val=d.get("max_val"),
                   color=d.get("color", "#2196f3"))


# ---------------------------------------------------------------------------
# Button
# ---------------------------------------------------------------------------

class Button(Widget):
    KIND = "button"

    def __init__(self, name, label="", binding=None, press_value=1.0, release_value=0.0):
        super().__init__(name, label, binding)
        self.press_value = press_value
        self.release_value = release_value
        self._pressed = False

    def press(self):
        self._pressed = True
        self.set_value(self.press_value)

    def release(self):
        self._pressed = False
        self.set_value(self.release_value)

    def is_pressed(self):
        return self._pressed

    def to_dict(self):
        d = super().to_dict()
        d.update(press_value=self.press_value, release_value=self.release_value)
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding,
                   press_value=float(d.get("press_value", 1.0)),
                   release_value=float(d.get("release_value", 0.0)))


# ---------------------------------------------------------------------------
# TrackBar (slider)
# ---------------------------------------------------------------------------

class TrackBar(Widget):
    KIND = "trackbar"

    def __init__(self, name, label="", binding=None, min_val=0.0, max_val=100.0,
                 step=1.0, initial=0.0):
        super().__init__(name, label, binding)
        self.min_val = min_val
        self.max_val = max_val
        self.step = step
        self._value = float(initial)

    def set_position(self, value):
        clamped = max(self.min_val, min(self.max_val, float(value)))
        self.set_value(clamped)

    def fraction(self):
        span = self.max_val - self.min_val
        if span == 0:
            return 0.0
        return (float(self._value) - self.min_val) / span

    def to_dict(self):
        d = super().to_dict()
        d.update(min_val=self.min_val, max_val=self.max_val, step=self.step,
                 initial=self._value)
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding,
                   min_val=float(d.get("min_val", 0.0)), max_val=float(d.get("max_val", 100.0)),
                   step=float(d.get("step", 1.0)), initial=float(d.get("initial", 0.0)))


# ---------------------------------------------------------------------------
# Panel (a named collection of widgets)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# BusStats — live CAN/SOME/IP/DoIP bus statistics (CANoe Bus Statistics parity)
# ---------------------------------------------------------------------------

class BusStats(Widget):
    """Live bus statistics: frame rate, error counters, utilization.

    Accumulates frames pushed via record_frame() / record_error() and exposes
    rolling-window metrics: fps, bits/s utilization, error rate, and a sample
    deque for graphing.  Covers the CANoe Bus Statistics window audit gap.
    """
    KIND = "bus_stats"
    _WINDOW = 1.0  # rolling window in seconds

    def __init__(self, name, label="", binding=None, bus="can0",
                 nominal_bps: int = 500_000, max_samples: int = 500):
        super().__init__(name, label, binding)
        self.bus = bus
        self.nominal_bps = nominal_bps          # 500k CAN / 1M CAN-FD / 100M Eth
        self._frames: collections.deque = collections.deque()   # (t, dlc)
        self._errors: collections.deque = collections.deque()   # (t,)
        self._stats_samples: Deque[Tuple[float, dict]] = collections.deque(maxlen=max_samples)
        self._lock = threading.Lock()
        self._t0 = time.monotonic()

    def record_frame(self, dlc: int = 8):
        """Call on every received/transmitted CAN frame."""
        t = time.monotonic()
        with self._lock:
            self._frames.append((t, dlc))
            self._evict(t)

    def record_error(self):
        """Call on bus error (stuffing, CRC, form, ACK, bit errors)."""
        t = time.monotonic()
        with self._lock:
            self._errors.append(t)
            self._evict(t)

    def _evict(self, now: float):
        cutoff = now - self._WINDOW
        while self._frames and self._frames[0][0] < cutoff:
            self._frames.popleft()
        while self._errors and self._errors[0] < cutoff:
            self._errors.popleft()

    def snapshot(self) -> dict:
        """Return current rolling-window stats dict."""
        t = time.monotonic()
        with self._lock:
            self._evict(t)
            n_frames = len(self._frames)
            n_errors = len(self._errors)
            bits = sum((dlc + 8) * 10 for _, dlc in self._frames)  # approx frame bits
        fps = n_frames / self._WINDOW
        utilization = min(1.0, bits / (self.nominal_bps * self._WINDOW))
        error_rate = n_errors / max(n_frames, 1)
        s = {
            "bus": self.bus,
            "fps": round(fps, 1),
            "utilization_pct": round(utilization * 100, 1),
            "error_count": n_errors,
            "error_rate": round(error_rate, 4),
            "frame_count": n_frames,
        }
        self._stats_samples.append((t - self._t0, s))
        return s

    def set_value(self, value):
        """Accepts a dict or numeric frame count — used by the sysvar binding path."""
        if isinstance(value, dict):
            self._value = value
        else:
            self.record_frame(int(value))
            self._value = self.snapshot()
        self._notify(self._value)

    def history(self) -> list:
        return list(self._stats_samples)

    def to_dict(self):
        d = super().to_dict()
        d.update(bus=self.bus, nominal_bps=self.nominal_bps)
        return d

    @classmethod
    def from_dict(cls, d):
        binding = Binding.from_dict(d["binding"]) if "binding" in d else None
        return cls(name=d["name"], label=d.get("label", d["name"]), binding=binding,
                   bus=d.get("bus", "can0"),
                   nominal_bps=int(d.get("nominal_bps", 500_000)))


_WIDGET_TYPES = {
    "led": LED, "lcd": LCD, "bar": Bar,
    "graph": Graph, "button": Button, "trackbar": TrackBar,
    "bus_stats": BusStats,
}


class Panel:
    """A named collection of widgets with sysvar-binding support."""

    def __init__(self, name: str, widgets: Optional[List[Widget]] = None):
        self.name = name
        self._widgets: List[Widget] = widgets or []
        self._by_name: dict = {w.name: w for w in self._widgets}

    def add(self, widget: Widget):
        self._widgets.append(widget)
        self._by_name[widget.name] = widget

    def get(self, name: str) -> Optional[Widget]:
        return self._by_name.get(name)

    def widgets(self) -> List[Widget]:
        return list(self._widgets)

    def to_dict(self):
        return {"name": self.name, "widgets": [w.to_dict() for w in self._widgets]}

    @classmethod
    def from_dict(cls, d):
        widgets = []
        for wd in d.get("widgets", []):
            klass = _WIDGET_TYPES.get(wd.get("kind", ""))
            if klass:
                widgets.append(klass.from_dict(wd))
        return cls(name=d["name"], widgets=widgets)

    def connect_sysvars(self, sysvar_get, sysvar_set):
        """Wire bindings: each widget with a sysvar binding gets a listener that calls sysvar_set,
        and the panel's update_from_sysvars() will call sysvar_get to refresh read-only widgets."""
        self._sysvar_get = sysvar_get
        self._sysvar_set = sysvar_set
        for w in self._widgets:
            if w.binding and w.binding.kind == "sysvar" and not w.binding.read_only:
                def _make_setter(widget):
                    def _on_change(value):
                        try:
                            raw = (float(value) - widget.binding.offset) / widget.binding.scale
                            sysvar_set(widget.binding.target, raw)
                        except Exception:
                            pass
                    return _on_change
                w.on_change(_make_setter(w))

    def update_from_sysvars(self):
        """Pull current sysvar values into all bound widgets (call this on a timer)."""
        if not hasattr(self, "_sysvar_get"):
            return
        for w in self._widgets:
            if w.binding and w.binding.kind == "sysvar":
                raw = self._sysvar_get(w.binding.target, None)
                if raw is not None:
                    physical = float(raw) * w.binding.scale + w.binding.offset
                    w._value = physical
