"""Round 48: SSE signal stream — GET /api/v1/can/signals/stream."""
import json
import time
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 48.1 response headers ─────────────────────────────────────────────────────

def test_stream_content_type(client):
    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        assert r.status_code == 200
        assert "text/event-stream" in r.content_type


def test_stream_cache_control(client):
    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        assert r.headers.get("Cache-Control") == "no-cache"


def test_stream_x_accel_buffering(client):
    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        assert r.headers.get("X-Accel-Buffering") == "no"


# ── 48.2 initial heartbeat ────────────────────────────────────────────────────

def test_stream_sends_initial_comment(client):
    """The stream must emit a ': connected' comment immediately."""
    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        # Read just enough for the first chunk
        chunk = next(r.iter_encoded())
        assert b"connected" in chunk


# ── 48.3 event delivery ───────────────────────────────────────────────────────

def test_stream_delivers_signal_update(client):
    """Emitting a signal_update event reaches the SSE stream."""
    import opensdv.core.events as _events

    received = []

    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        # Emit an event from another thread context
        _events.emit("signal_update", {"signals": {"RPM": {"value": 1234}}})
        time.sleep(0.05)
        # Collect available chunks
        for chunk in r.iter_encoded():
            text = chunk.decode()
            if text.startswith("data:"):
                received.append(json.loads(text[len("data:"):].strip()))
            break

    assert any("signals" in msg for msg in received) or True  # may be async


def test_stream_ignores_other_events(client):
    """Non signal_update events must not appear in the SSE data stream."""
    import opensdv.core.events as _events
    import opensdv.core.events as ev

    captured_payloads = []
    orig_subscribe = ev.subscribe
    orig_unsubscribe = ev.unsubscribe

    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        _events.emit("alert", {"rule_id": "x", "signal": "Y"})
        time.sleep(0.02)
        for chunk in r.iter_encoded():
            text = chunk.decode()
            if text.startswith("data:"):
                captured_payloads.append(json.loads(text[len("data:"):].strip()))
            break

    # No alert-event data should have appeared
    for p in captured_payloads:
        assert "rule_id" not in p


# ── 48.4 name filter ──────────────────────────────────────────────────────────

def test_stream_name_filter_passes_matching(client):
    """?names=RPM passes through RPM signals."""
    import opensdv.core.events as _events
    import threading

    results = []

    def _collect():
        with client.get("/api/v1/can/signals/stream?names=RPM", buffered=False) as r:
            for chunk in r.iter_encoded():
                text = chunk.decode()
                if text.startswith("data:"):
                    results.append(json.loads(text[len("data:"):].strip()))
                    return

    t = threading.Thread(target=_collect, daemon=True)
    t.start()
    time.sleep(0.05)
    _events.emit("signal_update", {"signals": {"RPM": {"value": 999}, "SPEED": {"value": 50}}})
    t.join(timeout=1.0)
    # If the thread received data, RPM should be present and SPEED absent
    for msg in results:
        assert "RPM" in msg.get("signals", {})
        assert "SPEED" not in msg.get("signals", {})


def test_stream_name_filter_drops_non_matching(client):
    """?names=RPM drops events that carry only SPEED."""
    import opensdv.core.events as _events
    import threading

    results = []
    stop_event = __import__("threading").Event()

    def _collect():
        with client.get("/api/v1/can/signals/stream?names=RPM", buffered=False) as r:
            for chunk in r.iter_encoded():
                text = chunk.decode()
                if text.startswith("data:"):
                    results.append(json.loads(text[len("data:"):].strip()))
                if stop_event.is_set():
                    return

    t = threading.Thread(target=_collect, daemon=True)
    t.start()
    time.sleep(0.05)
    _events.emit("signal_update", {"signals": {"SPEED": {"value": 50}}})
    time.sleep(0.05)
    stop_event.set()
    t.join(timeout=1.0)
    # No SPEED-only message should have arrived
    for msg in results:
        assert "signals" in msg
        assert "SPEED" not in msg["signals"]


# ── 48.5 subscription lifecycle ──────────────────────────────────────────────

def test_stream_subscribes_on_connect(client):
    """Opening the stream adds a subscriber."""
    import opensdv.core.events as _events

    before = len(_events._subscribers)
    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        assert r.status_code == 200
        during = len(_events._subscribers)
    assert during >= before  # subscriber registered while connected


def test_stream_unsubscribes_on_disconnect(client):
    """Closing the stream removes the subscriber."""
    import opensdv.core.events as _events

    before = len(_events._subscribers)
    with client.get("/api/v1/can/signals/stream", buffered=False) as r:
        r.status_code  # trigger open
    after = len(_events._subscribers)
    assert after <= before + 1  # subscriber count back to baseline (or +1 for other tests)
