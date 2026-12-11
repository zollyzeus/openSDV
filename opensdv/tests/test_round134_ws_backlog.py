"""Round 134: Event backlog — ring buffer for reconnecting WebSocket clients."""
import pytest
import time


# ── 134.1 backlog ring buffer ─────────────────────────────────────────────────

def test_emit_stores_in_backlog():
    from opensdv.core.events import emit, backlog, reset_backlog
    reset_backlog()
    emit("signal_update", {"signals": {"RPM": 3000}})
    entries = backlog(event="signal_update")
    assert len(entries) == 1
    assert entries[0]["data"]["signals"]["RPM"] == 3000


def test_backlog_respects_maxlen():
    from opensdv.core.events import emit, backlog, reset_backlog, _BACKLOG_MAXLEN
    reset_backlog()
    for i in range(_BACKLOG_MAXLEN + 20):
        emit("test_evt", {"i": i})
    entries = backlog(event="test_evt")
    assert len(entries) <= _BACKLOG_MAXLEN


def test_backlog_event_filter():
    from opensdv.core.events import emit, backlog, reset_backlog
    reset_backlog()
    emit("alert", {"signal": "RPM", "value": 9000})
    emit("frame", {"id": 0x100, "data": "00" * 8})
    alerts = backlog(event="alert")
    frames = backlog(event="frame")
    assert len(alerts) == 1
    assert len(frames) == 1


def test_backlog_no_filter_returns_all():
    from opensdv.core.events import emit, backlog, reset_backlog
    reset_backlog()
    emit("alert", {"x": 1})
    emit("frame", {"x": 2})
    emit("job", {"x": 3})
    all_entries = backlog()
    assert len(all_entries) == 3


def test_backlog_limit():
    from opensdv.core.events import emit, backlog, reset_backlog
    reset_backlog()
    for i in range(30):
        emit("frame", {"i": i})
    entries = backlog(event="frame", limit=10)
    assert len(entries) == 10
    # Should be the most recent 10
    assert entries[-1]["data"]["i"] == 29


def test_backlog_entries_have_ts_field():
    from opensdv.core.events import emit, backlog, reset_backlog
    reset_backlog()
    t0 = time.time()
    emit("signal_update", {"signals": {}})
    entries = backlog(event="signal_update")
    assert entries[0]["ts"] >= t0
    assert entries[0]["event"] == "signal_update"


# ── 134.2 /ws/backlog REST endpoint ──────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_ws_backlog_endpoint_returns_200(client):
    r = client.get("/api/v1/ws/backlog")
    assert r.status_code == 200


def test_ws_backlog_endpoint_returns_entries_and_count(client):
    from opensdv.core.events import emit, reset_backlog
    reset_backlog()
    emit("alert", {"signal": "Speed", "value": 200})
    r = client.get("/api/v1/ws/backlog?event=alert")
    data = r.get_json()
    assert "entries" in data
    assert "count" in data
    assert data["count"] >= 1


def test_ws_backlog_limit_param(client):
    from opensdv.core.events import emit, reset_backlog
    reset_backlog()
    for i in range(20):
        emit("frame", {"i": i})
    r = client.get("/api/v1/ws/backlog?event=frame&limit=5")
    data = r.get_json()
    assert data["count"] == 5
