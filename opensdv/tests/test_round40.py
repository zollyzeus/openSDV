"""Round 40: signal history plot — per-signal stats endpoint + UI wiring."""
import time
import pytest

from opensdv.core.signals import SignalStore


# ---- 40.1 SignalStore.signal_stats ------------------------------------------

def _store_with_samples(name, values):
    store = SignalStore()
    now = time.time()
    for v in values:
        with store._lock:
            store.latest[name] = {"value": v, "unit": "rpm", "message": "M", "time": now}
            st = store._stats.get(name)
            if st is None:
                store._stats[name] = {"min": v, "max": v, "sum": v, "count": 1}
            else:
                if v < st["min"]: st["min"] = v
                if v > st["max"]: st["max"] = v
                st["sum"] += v
                st["count"] += 1
    return store


def test_signal_stats_returns_none_for_unknown():
    assert SignalStore().signal_stats("X") is None


def test_signal_stats_min():
    store = _store_with_samples("RPM", [1000.0, 3000.0, 2000.0])
    assert store.signal_stats("RPM")["min"] == 1000.0


def test_signal_stats_max():
    store = _store_with_samples("RPM", [1000.0, 3000.0, 2000.0])
    assert store.signal_stats("RPM")["max"] == 3000.0


def test_signal_stats_mean():
    store = _store_with_samples("RPM", [1000.0, 2000.0, 3000.0])
    assert abs(store.signal_stats("RPM")["mean"] - 2000.0) < 1e-6


def test_signal_stats_count():
    store = _store_with_samples("RPM", [1.0, 2.0, 3.0])
    assert store.signal_stats("RPM")["count"] == 3


def test_signal_stats_single_sample():
    store = _store_with_samples("V", [42.0])
    st = store.signal_stats("V")
    assert st["min"] == st["max"] == st["mean"] == 42.0
    assert st["count"] == 1


# ---- 40.2 REST endpoint GET /can/signals/<name>/stats -----------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_stats_endpoint_unknown_signal(client):
    r = client.get("/api/v1/can/signals/NOSIGNAL/stats")
    assert r.status_code == 404


def test_stats_endpoint_returns_200_with_data(client, monkeypatch):
    import opensdv.runtime as rt
    with rt.signals._lock:
        rt.signals._stats["RPM_TEST"] = {"min": 100.0, "max": 5000.0, "sum": 2550.0, "count": 2}
        rt.signals.latest["RPM_TEST"] = {"value": 2550.0, "unit": "rpm", "message": "M",
                                          "time": time.time()}
    r = client.get("/api/v1/can/signals/RPM_TEST/stats")
    assert r.status_code == 200
    body = r.get_json()
    assert body["name"] == "RPM_TEST"
    assert body["min"] == 100.0
    assert body["max"] == 5000.0
    assert body["count"] == 2


def test_stats_endpoint_mean_calculated(client, monkeypatch):
    import opensdv.runtime as rt
    with rt.signals._lock:
        rt.signals._stats["TEMP_40"] = {"min": 20.0, "max": 80.0, "sum": 150.0, "count": 3}
        rt.signals.latest["TEMP_40"] = {"value": 50.0, "unit": "°C", "message": "M",
                                         "time": time.time()}
    r = client.get("/api/v1/can/signals/TEMP_40/stats")
    assert abs(r.get_json()["mean"] - 50.0) < 1e-3


# ---- 40.3 history endpoint regression ---------------------------------------

def test_history_endpoint_unknown_signal(client):
    r = client.get("/api/v1/can/signals/UNKN_40/history")
    assert r.status_code == 404


def test_signals_history_batch_still_works(client):
    r = client.get("/api/v1/can/signals/history?names=RPM,SPEED")
    assert r.status_code == 200
    assert "series" in r.get_json()
