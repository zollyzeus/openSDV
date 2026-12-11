"""
event_bus.py — Lightweight publish/subscribe bus for workbench script hooks.

Scripts register handlers with decorators:
    @on_message(0x200)          # fires on every CAN frame with that ID
    @on_message("VehicleSpeed") # fires on every UART signal by name
    @on_timer(100)              # fires every 100 ms (approximate, QTimer-driven)
    @on_key('a')                # fires when key 'a' pressed in workbench

The workbench calls EventBus.publish_can(msg_id, data),
EventBus.publish_signal(name, value), and EventBus.tick_timers() from its
existing threads / heartbeat timer.
"""
from __future__ import annotations
import threading
from typing import Callable


class EventBus:
    _lock = threading.Lock()
    _can_handlers:    dict = {}   # can_id → [fn]
    _signal_handlers: dict = {}   # signal_name → [fn]
    _timer_handlers:  dict = {}   # interval_ms → [(countdown, fn)]
    _key_handlers:    dict = {}   # key_char → [fn]
    _loaded_modules: list = []

    @classmethod
    def register_can(cls, can_id: int, fn: Callable) -> None:
        with cls._lock:
            cls._can_handlers.setdefault(can_id, []).append(fn)

    @classmethod
    def register_signal(cls, name: str, fn: Callable) -> None:
        with cls._lock:
            cls._signal_handlers.setdefault(name, []).append(fn)

    @classmethod
    def register_timer(cls, interval_ms: int, fn: Callable) -> None:
        with cls._lock:
            cls._timer_handlers.setdefault(interval_ms, []).append((interval_ms, fn))

    @classmethod
    def register_key(cls, key: str, fn: Callable) -> None:
        with cls._lock:
            cls._key_handlers.setdefault(key, []).append(fn)

    @classmethod
    def publish_can(cls, can_id: int, data: bytes) -> None:
        with cls._lock:
            handlers = list(cls._can_handlers.get(can_id, []))
        for fn in handlers:
            try:
                fn(can_id, data)
            except Exception:
                pass

    @classmethod
    def publish_signal(cls, name: str, value: str) -> None:
        with cls._lock:
            handlers = list(cls._signal_handlers.get(name, []))
        for fn in handlers:
            try:
                fn(name, value)
            except Exception:
                pass

    @classmethod
    def tick_timers(cls, elapsed_ms: int = 100) -> None:
        with cls._lock:
            for interval_ms, entries in list(cls._timer_handlers.items()):
                new_entries = []
                for countdown, fn in entries:
                    countdown -= elapsed_ms
                    if countdown <= 0:
                        new_entries.append((interval_ms, fn))
                        try:
                            fn()
                        except Exception:
                            pass
                    else:
                        new_entries.append((countdown, fn))
                cls._timer_handlers[interval_ms] = new_entries

    @classmethod
    def publish_key(cls, key: str) -> None:
        with cls._lock:
            handlers = list(cls._key_handlers.get(key, []))
        for fn in handlers:
            try:
                fn(key)
            except Exception:
                pass

    @classmethod
    def handler_count(cls) -> int:
        with cls._lock:
            return (sum(len(v) for v in cls._can_handlers.values()) +
                    sum(len(v) for v in cls._signal_handlers.values()) +
                    sum(len(v) for v in cls._timer_handlers.values()) +
                    sum(len(v) for v in cls._key_handlers.values()))

    @classmethod
    def clear(cls) -> None:
        with cls._lock:
            cls._can_handlers.clear()
            cls._signal_handlers.clear()
            cls._timer_handlers.clear()
            cls._key_handlers.clear()
            cls._loaded_modules.clear()

    @classmethod
    def loaded_scripts(cls) -> list:
        return [m["path"] for m in cls._loaded_modules]

    @classmethod
    def load_script(cls, path: str) -> str:
        """Execute a script in its own isolated namespace. Returns '' on success or traceback."""
        ns: dict = {
            "__file__": path,
            "__name__": f"capl_script_{len(cls._loaded_modules)}",
            "on_message": on_message,
            "on_timer":   on_timer,
            "on_key":     on_key,
            "bus":        cls,
            "print":      print,
        }
        try:
            with open(path) as f:
                source = f.read()
            code = compile(source, path, "exec")
            exec(code, ns)  # noqa: S102
            cls._loaded_modules.append({"path": path, "ns": ns})
            return ""
        except Exception:
            import traceback
            return traceback.format_exc()


def on_message(id_or_name):
    """Decorator: @on_message(0x200) or @on_message('VehicleSpeed')"""
    def decorator(fn: Callable) -> Callable:
        if isinstance(id_or_name, int):
            EventBus.register_can(id_or_name, fn)
        else:
            EventBus.register_signal(str(id_or_name), fn)
        return fn
    return decorator


def on_timer(interval_ms: int):
    """Decorator: @on_timer(100)  — fires every ~100 ms"""
    def decorator(fn: Callable) -> Callable:
        EventBus.register_timer(interval_ms, fn)
        return fn
    return decorator


def on_key(key: str):
    """Decorator: @on_key('a')"""
    def decorator(fn: Callable) -> Callable:
        EventBus.register_key(key, fn)
        return fn
    return decorator
