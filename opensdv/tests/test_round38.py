"""Round 38: SocketIO signal_update push — partial_snapshot and runtime wiring."""
import time
import pytest

from opensdv.core.signals import SignalStore


# ---- 38.1 SignalStore.partial_snapshot --------------------------------------

def _store_with_signal(name="RPM", value=3000.0, msg="EngineData", unit="rpm"):
    store = SignalStore()
    entry = {"id": 0x100, "data": "", "time": time.time()}
    with store._lock:
        store.latest[name] = {"value": value, "unit": unit, "message": msg, "time": time.time()}
    return store


def test_partial_snapshot_returns_known_signal():
    store = _store_with_signal()
    snap = store.partial_snapshot(["RPM"])
    assert "RPM" in snap
    assert snap["RPM"]["value"] == 3000.0


def test_partial_snapshot_skips_unknown_signal():
    store = _store_with_signal()
    snap = store.partial_snapshot(["NONEXISTENT"])
    assert snap == {}


def test_partial_snapshot_skips_stale_signal():
    store = SignalStore(stale_after=0.001)
    with store._lock:
        store.latest["OLD"] = {"value": 1.0, "unit": "", "message": "", "time": time.time() - 5.0}
    snap = store.partial_snapshot(["OLD"])
    assert snap == {}


def test_partial_snapshot_includes_forced_even_if_stale():
    store = SignalStore(stale_after=0.001)
    with store._lock:
        store.latest["X"] = {"value": 1.0, "unit": "", "message": "", "time": time.time() - 5.0}
    store.force("X", 99.0)
    snap = store.partial_snapshot(["X"])
    assert "X" in snap
    assert snap["X"]["value"] == 99.0
    assert snap["X"].get("forced") is True


def test_partial_snapshot_applies_forced_value():
    store = _store_with_signal("RPM", 3000.0)
    store.force("RPM", 5000.0)
    snap = store.partial_snapshot(["RPM"])
    assert snap["RPM"]["value"] == 5000.0
    assert snap["RPM"].get("forced") is True


def test_partial_snapshot_subset_of_names():
    store = SignalStore()
    now = time.time()
    with store._lock:
        store.latest["A"] = {"value": 1.0, "unit": "", "message": "", "time": now}
        store.latest["B"] = {"value": 2.0, "unit": "", "message": "", "time": now}
    snap = store.partial_snapshot(["A"])
    assert "A" in snap
    assert "B" not in snap


def test_partial_snapshot_multiple_names():
    store = SignalStore()
    now = time.time()
    with store._lock:
        store.latest["A"] = {"value": 1.0, "unit": "", "message": "", "time": now}
        store.latest["B"] = {"value": 2.0, "unit": "", "message": "", "time": now}
    snap = store.partial_snapshot(["A", "B"])
    assert set(snap.keys()) == {"A", "B"}


# ---- 38.2 _push_signals listener emits signal_update -----------------------

def test_push_signals_emits_event(monkeypatch):
    emitted = []
    import opensdv.core.events as events_mod
    monkeypatch.setattr(events_mod, "emit", lambda ev, p: emitted.append((ev, p)))

    import opensdv.runtime as rt
    # Seed signals.latest so partial_snapshot returns something
    now = time.time()
    with rt.signals._lock:
        rt.signals.latest["RPM"] = {"value": 3000.0, "unit": "rpm", "message": "Eng", "time": now}

    rt._push_signals({"signals": {"RPM": 3000.0}, "time": now})

    assert any(ev == "signal_update" for ev, _ in emitted)
    sig_evt = next(p for ev, p in emitted if ev == "signal_update")
    assert "RPM" in sig_evt["signals"]


def test_push_signals_no_emit_for_empty_signals(monkeypatch):
    emitted = []
    import opensdv.core.events as events_mod
    monkeypatch.setattr(events_mod, "emit", lambda ev, p: emitted.append((ev, p)))
    import opensdv.runtime as rt
    rt._push_signals({"signals": {}, "time": time.time()})
    assert not any(ev == "signal_update" for ev, _ in emitted)


def test_push_signals_no_emit_when_no_signals_key(monkeypatch):
    emitted = []
    import opensdv.core.events as events_mod
    monkeypatch.setattr(events_mod, "emit", lambda ev, p: emitted.append((ev, p)))
    import opensdv.runtime as rt
    rt._push_signals({"id": 0x100, "data": "00"})
    assert not any(ev == "signal_update" for ev, _ in emitted)


# ---- 38.3 REST: signals endpoint still works (regression) -------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_signals_endpoint_still_returns_200(client):
    r = client.get("/api/v1/can/signals")
    assert r.status_code == 200
    assert "signals" in r.get_json()


def test_signals_stats_endpoint_still_works(client):
    r = client.get("/api/v1/can/signals?stats=1")
    assert r.status_code == 200
