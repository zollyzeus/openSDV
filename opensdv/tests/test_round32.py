"""Round 32: signal forcing — passive override in snapshots + active re-transmission."""
import time

import pytest

from opensdv.core.signals import SignalStore
from opensdv.core.force import ForceRegistry


# ---- helpers ----------------------------------------------------------------

def _store_with_rpm(value=1000.0):
    from opensdv.core.dbc import Message, Signal
    store = SignalStore()
    msg = Message(id=0x600, name="Engine", dlc=2, sender="ECU",
                  signals={"RPM": Signal("RPM", start=0, length=16, big_endian=False,
                                         signed=False, factor=1.0, offset=0.0,
                                         minimum=0.0, maximum=8000.0, unit="rpm")})
    db = {0x600: msg}
    raw = int(value)
    entry = {"id": 0x600, "data": bytes([raw & 0xFF, (raw >> 8) & 0xFF]).hex(), "time": time.time()}
    store.on_frame(entry, [db])
    return store, msg


# ---- 32.1 SignalStore.force() substitutes value in snapshot -----------------

def test_force_substitutes_snapshot_value():
    store, _ = _store_with_rpm(1000.0)
    store.force("RPM", 5000.0)
    snap = store.snapshot()
    assert snap["RPM"]["value"] == pytest.approx(5000.0)
    assert snap["RPM"]["forced"] is True


def test_force_substitutes_snapshot_with_stats_value():
    store, _ = _store_with_rpm(1000.0)
    store.force("RPM", 4000.0)
    snap = store.snapshot_with_stats()
    assert snap["RPM"]["value"] == pytest.approx(4000.0)
    assert snap["RPM"]["forced"] is True


def test_release_restores_real_value():
    store, _ = _store_with_rpm(2000.0)
    store.force("RPM", 9999.0)
    store.release("RPM")
    snap = store.snapshot()
    assert snap["RPM"]["value"] == pytest.approx(2000.0)
    assert not snap["RPM"].get("forced")


def test_force_keeps_stale_signal_visible():
    store, _ = _store_with_rpm(500.0)
    store.stale_after = 0.0  # make everything stale immediately
    store.force("RPM", 1234.0)
    snap = store.snapshot()
    assert "RPM" in snap  # forced signals bypass stale check
    assert snap["RPM"]["value"] == pytest.approx(1234.0)


def test_release_returns_true_when_forced():
    store, _ = _store_with_rpm()
    store.force("RPM", 1.0)
    assert store.release("RPM") is True


def test_release_returns_false_when_not_forced():
    store, _ = _store_with_rpm()
    assert store.release("RPM") is False


def test_clear_also_clears_forced():
    store, _ = _store_with_rpm()
    store.force("RPM", 7000.0)
    store.clear()
    assert store.forced_values() == {}


# ---- 32.2 ForceRegistry passive (no active transmitter) --------------------

def test_force_registry_passive():
    reg = ForceRegistry()
    reg.set("RPM", 3000.0)
    overrides = reg.get_overrides()
    assert overrides == {"RPM": 3000.0}


def test_force_registry_release():
    reg = ForceRegistry()
    reg.set("Speed", 60.0)
    assert reg.release("Speed") is True
    assert "Speed" not in reg.get_overrides()


def test_force_registry_list_all():
    reg = ForceRegistry()
    reg.set("RPM", 1000.0)
    reg.set("Temp", 90.0)
    items = {r["signal"]: r["value"] for r in reg.list_all()}
    assert items["RPM"] == pytest.approx(1000.0)
    assert items["Temp"] == pytest.approx(90.0)


# ---- 32.3 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_list_forced_empty(client):
    r = client.get("/api/v1/can/signals/forced")
    assert r.status_code == 200
    assert "forced" in r.get_json()


def test_force_signal_endpoint(client):
    # First inject a real signal
    import time as _t
    from opensdv.runtime import signals as sig_store
    from opensdv.core.dbc import Message, Signal
    msg = Message(id=0x601, name="FTest", dlc=2, sender="T",
                  signals={"FVAL": Signal("FVAL", start=0, length=16, big_endian=False,
                                          signed=False, factor=1.0, offset=0.0,
                                          minimum=0.0, maximum=100.0, unit="")})
    entry = {"id": 0x601, "data": "1400", "time": _t.time()}
    sig_store.on_frame(entry, [{0x601: msg}])

    r = client.put("/api/v1/can/signals/FVAL/force", json={"value": 99.0, "period_ms": 100})
    assert r.status_code == 200
    body = r.get_json()
    assert body["value"] == pytest.approx(99.0)


def test_release_force_endpoint(client):
    from opensdv.runtime import signals as sig_store
    sig_store.force("FVAL2", 42.0)
    r = client.delete("/api/v1/can/signals/FVAL2/force")
    assert r.status_code == 200
    assert r.get_json()["released"] == "FVAL2"


def test_force_missing_value_returns_400(client):
    r = client.put("/api/v1/can/signals/RPM/force", json={})
    assert r.status_code == 400


def test_get_signals_shows_forced_flag(client):
    from opensdv.runtime import signals as sig_store
    import time as _t
    from opensdv.core.dbc import Message, Signal
    msg = Message(id=0x602, name="FTest2", dlc=1, sender="T",
                  signals={"FVAL3": Signal("FVAL3", start=0, length=8, big_endian=False,
                                           signed=False, factor=1.0, offset=0.0,
                                           minimum=0.0, maximum=255.0, unit="")})
    entry = {"id": 0x602, "data": "aa", "time": _t.time()}
    sig_store.on_frame(entry, [{0x602: msg}])
    sig_store.force("FVAL3", 77.0)

    r = client.get("/api/v1/can/signals")
    body = r.get_json()
    assert body["signals"]["FVAL3"]["forced"] is True
    assert body["signals"]["FVAL3"]["value"] == pytest.approx(77.0)
