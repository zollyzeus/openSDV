"""Pushes live updates to connected UIs over SocketIO and to registered in-process subscribers."""
import collections
import threading
import time

_socketio = None
_subscribers = []  # list of (event_pattern, callback); "*" matches all events
_sub_lock = threading.Lock()

# Backlog: ring buffer of recent events per type for reconnecting clients
_BACKLOG_MAXLEN = 50
_backlog = collections.defaultdict(lambda: collections.deque(maxlen=_BACKLOG_MAXLEN))
_backlog_lock = threading.Lock()

# Heartbeat: emit "ping" every interval so clients detect stale connections
_HEARTBEAT_INTERVAL = 30  # seconds
_heartbeat_thread = None
_heartbeat_stop = threading.Event()


def attach(socketio):
    global _socketio, _heartbeat_thread
    _socketio = socketio
    _heartbeat_stop.clear()
    _heartbeat_thread = threading.Thread(target=_heartbeat_loop, daemon=True, name="ws-heartbeat")
    _heartbeat_thread.start()


def _heartbeat_loop():
    while not _heartbeat_stop.wait(_HEARTBEAT_INTERVAL):
        if _socketio is not None:
            try:
                _socketio.emit("ping", {"ts": time.time()})
            except Exception:
                pass


def subscribe(event, callback):
    """Register a callback for an event name. Use "*" to receive every event."""
    with _sub_lock:
        _subscribers.append((event, callback))


def unsubscribe(callback):
    with _sub_lock:
        _subscribers[:] = [(e, cb) for e, cb in _subscribers if cb is not callback]


def emit(event, payload, room=None):
    """Emit *event* with *payload* to all connected clients (or to a specific *room*).

    Also stores the event in the per-type backlog ring buffer and notifies
    in-process subscribers.
    """
    entry = {"event": event, "ts": time.time(), "data": payload}
    with _backlog_lock:
        _backlog[event].append(entry)
    if _socketio is not None:
        try:
            if room is not None:
                _socketio.emit(event, payload, room=room)
            else:
                _socketio.emit(event, payload)
        except Exception:
            pass
    with _sub_lock:
        targets = [(e, cb) for e, cb in _subscribers if e in (event, "*")]
    for _, cb in targets:
        try:
            cb(event, payload)
        except Exception:
            pass


def backlog(event=None, limit=None):
    """Return a list of recent buffered events (all types if *event* is None)."""
    with _backlog_lock:
        if event is not None:
            entries = list(_backlog.get(event, []))
        else:
            entries = sorted(
                (e for events_list in _backlog.values() for e in events_list),
                key=lambda e: e["ts"],
            )
    if limit is not None:
        entries = entries[-limit:]
    return entries


def reset_backlog():
    """Clear all buffered events (used in tests)."""
    with _backlog_lock:
        _backlog.clear()
