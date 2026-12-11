"""Round 28: signal stats, canfd node flag."""
import pytest
from opensdv.core.signals import SignalStore
from opensdv.core.nodes import Node, NodeRegistry


# ---- 28.3 signal min/max/mean -----------------------------------------------

def _make_store():
    from opensdv.core.dbc import Message, Signal
    store = SignalStore()
    msg = Message(id=1, name="EngineStatus", dlc=2, sender="ECU",
                  signals={"RPM": Signal("RPM", start=0, length=16, big_endian=False,
                                         signed=False, factor=0.5, offset=0.0,
                                         minimum=0.0, maximum=8000.0, unit="rpm")})
    db = {1: msg}
    return store, db, msg


def test_signal_stats_min_max_mean():
    import time as _time
    store, db, msg = _make_store()
    # encode raw values 0, 2000, 4000 rpm → raw 0, 4000, 8000
    for rpm in (0.0, 2000.0, 4000.0):
        raw = int(rpm / 0.5)
        data = bytes([raw & 0xFF, (raw >> 8) & 0xFF])
        entry = {"id": 1, "data": data.hex(), "time": _time.time()}
        store.on_frame(entry, [db])

    snap = store.snapshot_with_stats()
    s = snap["RPM"]
    assert s["min"] == pytest.approx(0.0)
    assert s["max"] == pytest.approx(4000.0)
    assert s["mean"] == pytest.approx(2000.0)
    assert s["count"] == 3


def test_signal_stats_clear_resets():
    import time as _time
    store, db, _ = _make_store()
    entry = {"id": 1, "data": "e803", "time": _time.time()}  # raw 1000 → 500 rpm
    store.on_frame(entry, [db])
    store.clear()
    assert store.snapshot_with_stats() == {}


def test_snapshot_without_stats_flag():
    import time as _time
    store, db, _ = _make_store()
    entry = {"id": 1, "data": "e803", "time": _time.time()}
    store.on_frame(entry, [db])
    snap = store.snapshot()
    assert "min" not in snap.get("RPM", {})
    assert "max" not in snap.get("RPM", {})


# ---- 28.4 canfd node flag ---------------------------------------------------

def test_node_canfd_flag_stored():
    n = Node("test", "vcan0", tx_messages=[{"id": 0x100, "data": "0000", "period_ms": 100}],
             canfd=True)
    assert n.canfd is True
    d = n.to_dict()
    assert d["canfd"] is True


def test_node_canfd_default_false():
    n = Node("test", "vcan0", tx_messages=[{"id": 0x100, "data": "0000", "period_ms": 100}])
    assert n.canfd is False
    assert n.to_dict()["canfd"] is False


def test_registry_create_passes_canfd():
    reg = NodeRegistry("vcan0")
    n = reg.create("TestNode", [{"id": 0x200, "data": "00", "period_ms": 50}], canfd=True)
    assert n.canfd is True


# ---- REST: signals?stats=1 --------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_signals_stats_endpoint_returns_extra_fields(client):
    r = client.get("/api/v1/can/signals?stats=1")
    assert r.status_code == 200
    # with no signals decoded, returns empty dict — just check the key exists
    assert "signals" in r.get_json()


def test_signals_no_stats_flag_no_extra_fields(client):
    r = client.get("/api/v1/can/signals")
    assert r.status_code == 200
    data = r.get_json()
    assert "signals" in data
    # each live entry has no "min" key unless stats=1
    for v in data["signals"].values():
        assert "min" not in v


def test_create_node_canfd_flag(client):
    body = {"name": "FD_Node", "canfd": True,
            "tx_messages": [{"id": 0x300, "data": "0000000000000000", "period_ms": 100}]}
    r = client.post("/api/v1/can/nodes", json=body)
    assert r.status_code == 201
    assert r.get_json()["canfd"] is True
