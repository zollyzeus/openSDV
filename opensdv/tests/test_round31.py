"""Round 31: signal analysis — cycle-time stddev, value histogram, sparkline endpoint."""
import math
import time

import pytest

from opensdv.core.stats import ChannelStats
from opensdv.core.signals import SignalStore


# ---- 31.1 cycle-time stddev in ChannelStats ---------------------------------

def _stats_with_frames(intervals_ms):
    """Build a ChannelStats from a sequence of inter-frame intervals."""
    cs = ChannelStats()
    t = 1_000_000.0
    cs.on_frame({"id": 0x100, "data": "00", "time": t, "channel": "vcan0"})
    for ms in intervals_ms:
        t += ms / 1000.0
        cs.on_frame({"id": 0x100, "data": "00", "time": t, "channel": "vcan0"})
    return cs


def test_cycle_time_stddev_uniform():
    cs = _stats_with_frames([10, 10, 10, 10])
    snap = cs.snapshot()
    cyc = snap["messages"][0]["cycle_ms"]
    assert cyc["stddev"] == pytest.approx(0.0, abs=1e-9)
    assert cyc["avg"] == pytest.approx(10.0)


def test_cycle_time_stddev_mixed():
    # 5 ms and 15 ms alternating: avg=10, stddev=5
    cs = _stats_with_frames([5, 15, 5, 15])
    snap = cs.snapshot()
    cyc = snap["messages"][0]["cycle_ms"]
    assert cyc["stddev"] == pytest.approx(5.0, abs=0.5)


def test_cycle_time_keys_present():
    cs = _stats_with_frames([20, 20])
    snap = cs.snapshot()
    cyc = snap["messages"][0]["cycle_ms"]
    assert "min" in cyc and "max" in cyc and "avg" in cyc and "stddev" in cyc


def test_cycle_time_none_for_single_frame():
    cs = ChannelStats()
    cs.on_frame({"id": 0x200, "data": "00", "time": 1e6, "channel": "vcan0"})
    snap = cs.snapshot()
    assert snap["messages"][0]["cycle_ms"] is None


# ---- 31.2 histogram endpoint ------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _load_signal(client, values):
    """Inject RPM signal values into the test app's runtime, clearing prior state first."""
    import time as _time
    from opensdv.runtime import signals as sig_store
    from opensdv.core.dbc import Message, Signal
    # clear any RPM state left by other tests running before us in the full suite
    with sig_store._lock:
        sig_store.history.pop("RPM", None)
        sig_store.latest.pop("RPM", None)
        sig_store._stats.pop("RPM", None)
    msg = Message(id=0x500, name="TestMsg", dlc=2, sender="ECU",
                  signals={"RPM": Signal("RPM", start=0, length=16, big_endian=False,
                                         signed=False, factor=1.0, offset=0.0,
                                         minimum=0.0, maximum=10000.0, unit="rpm")})
    db = {0x500: msg}
    for v in values:
        raw = int(v) & 0xFFFF
        data = bytes([raw & 0xFF, (raw >> 8) & 0xFF])
        entry = {"id": 0x500, "data": data.hex(), "time": _time.time()}
        sig_store.on_frame(entry, [db])


def test_histogram_basic(client):
    _load_signal(client, range(0, 100, 10))  # 0,10,...,90
    r = client.get("/api/v1/can/signals/RPM/histogram?bins=5")
    assert r.status_code == 200
    body = r.get_json()
    assert "bins" in body
    assert len(body["bins"]) == 5
    total = sum(b["count"] for b in body["bins"])
    assert total == 10


def test_histogram_default_bins(client):
    _load_signal(client, range(100))
    r = client.get("/api/v1/can/signals/RPM/histogram")
    assert r.status_code == 200
    assert len(r.get_json()["bins"]) == 20


def test_histogram_bins_clamped(client):
    _load_signal(client, range(10))
    r = client.get("/api/v1/can/signals/RPM/histogram?bins=999")
    assert r.status_code == 200
    assert len(r.get_json()["bins"]) == 200


def test_histogram_not_found(client):
    r = client.get("/api/v1/can/signals/NoSuchSignal/histogram")
    assert r.status_code == 404


def test_histogram_all_same_value(client):
    import time as _time
    from opensdv.runtime import signals as sig_store
    from opensdv.core.dbc import Message, Signal
    msg = Message(id=0x501, name="ConstMsg", dlc=1, sender="ECU",
                  signals={"CONST": Signal("CONST", start=0, length=8, big_endian=False,
                                            signed=False, factor=1.0, offset=0.0,
                                            minimum=0.0, maximum=255.0, unit="")})
    db = {0x501: msg}
    for _ in range(5):
        entry = {"id": 0x501, "data": "2a", "time": _time.time()}
        sig_store.on_frame(entry, [db])
    r = client.get("/api/v1/can/signals/CONST/histogram?bins=10")
    assert r.status_code == 200
    body = r.get_json()
    assert len(body["bins"]) == 1
    assert body["bins"][0]["count"] == 5


def test_histogram_has_unit(client):
    _load_signal(client, [100, 200])
    r = client.get("/api/v1/can/signals/RPM/histogram")
    body = r.get_json()
    assert body.get("unit") == "rpm"


def test_histogram_sample_count(client):
    _load_signal(client, list(range(50)))
    r = client.get("/api/v1/can/signals/RPM/histogram?bins=10")
    body = r.get_json()
    assert body["sample_count"] >= 50


# ---- 31.3 history endpoint used by sparkline --------------------------------

def test_history_endpoint_multi_signal(client):
    _load_signal(client, [1000, 2000, 3000])
    r = client.get("/api/v1/can/signals/history?names=RPM&limit=10")
    assert r.status_code == 200
    body = r.get_json()
    assert "RPM" in body["series"]
    assert len(body["series"]["RPM"]) >= 3
