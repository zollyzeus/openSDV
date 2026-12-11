"""Round 135: WebSocket heartbeat — periodic 'ping' event keeps connections alive."""
import pytest


def test_heartbeat_thread_starts_on_attach():
    """attach(socketio) must start the heartbeat background thread."""
    import threading
    from opensdv.core import events
    initial = {t.name for t in threading.enumerate()}
    # Attach a mock socketio
    import types
    mock_sio = types.SimpleNamespace(emit=lambda *a, **kw: None)
    events.attach(mock_sio)
    current = {t.name for t in threading.enumerate()}
    assert "ws-heartbeat" in current, "ws-heartbeat thread not started after attach()"


def test_heartbeat_interval_is_positive():
    from opensdv.core.events import _HEARTBEAT_INTERVAL
    assert _HEARTBEAT_INTERVAL > 0


def test_heartbeat_interval_is_reasonable():
    from opensdv.core.events import _HEARTBEAT_INTERVAL
    assert 5 <= _HEARTBEAT_INTERVAL <= 120, \
        f"Heartbeat interval {_HEARTBEAT_INTERVAL}s is outside the 5-120s reasonable range"


def test_ping_appears_in_ws_events_endpoint():
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r2 = client.get("/api/v1/ws/events")
    data = r2.get_json()
    event_names = [e["name"] for e in data["events"]]
    assert "ping" in event_names


def test_events_module_has_reset_backlog():
    from opensdv.core.events import reset_backlog
    assert callable(reset_backlog)


def test_events_module_has_backlog():
    from opensdv.core.events import backlog
    assert callable(backlog)


def test_events_backlog_returns_list():
    from opensdv.core.events import backlog, reset_backlog
    reset_backlog()
    result = backlog()
    assert isinstance(result, list)


def test_attach_with_no_sio_no_crash():
    from opensdv.core import events
    events.attach(None)  # must not raise
    events.emit("test", {})  # must not raise when _socketio is None
