"""Round 47: signal time-window statistics — window_stats, window_stats_batch, REST."""
import time
import pytest
from opensdv.core.signals import SignalStore


# ── helpers ───────────────────────────────────────────────────────────────────

def _inject(store, name, values, spread_s=0.1):
    """Inject a list of values into store history at recent timestamps."""
    now = time.time()
    with store._lock:
        from collections import deque
        if name not in store.history:
            store.history[name] = deque(maxlen=store._maxlen)
        for i, v in enumerate(values):
            ts = now - (len(values) - 1 - i) * spread_s
            store.history[name].append((ts, v))
        store.latest[name] = {"value": values[-1], "unit": "", "message": "T", "time": now}


# ── 47.1 SignalStore.window_stats ─────────────────────────────────────────────

def test_window_stats_basic():
    store = SignalStore()
    _inject(store, "RPM", [1000.0, 2000.0, 3000.0])
    st = store.window_stats("RPM", 60)
    assert st is not None
    assert st["min"] == pytest.approx(1000.0)
    assert st["max"] == pytest.approx(3000.0)
    assert st["mean"] == pytest.approx(2000.0)
    assert st["count"] == 3
    assert st["window_s"] == 60


def test_window_stats_stddev():
    store = SignalStore()
    _inject(store, "X", [2.0, 4.0])
    st = store.window_stats("X", 60)
    assert st["stddev"] == pytest.approx(1.0)


def test_window_stats_unknown_signal_returns_none():
    store = SignalStore()
    assert store.window_stats("NOPE", 10) is None


def test_window_stats_empty_window_returns_none():
    store = SignalStore()
    with store._lock:
        from collections import deque
        store.history["OLD"] = deque([(time.time() - 9999, 5.0)], maxlen=2000)
    assert store.window_stats("OLD", 1) is None


def test_window_stats_single_value():
    store = SignalStore()
    _inject(store, "S", [42.0])
    st = store.window_stats("S", 60)
    assert st["min"] == pytest.approx(42.0)
    assert st["max"] == pytest.approx(42.0)
    assert st["stddev"] == pytest.approx(0.0)
    assert st["count"] == 1


def test_window_stats_window_s_in_result():
    store = SignalStore()
    _inject(store, "Y", [1.0, 2.0])
    st = store.window_stats("Y", 30)
    assert st["window_s"] == 30


# ── 47.2 SignalStore.window_stats_batch ───────────────────────────────────────

def test_window_stats_batch_basic():
    store = SignalStore()
    _inject(store, "A", [10.0, 20.0])
    _inject(store, "B", [5.0, 15.0])
    result = store.window_stats_batch(["A", "B"], 60)
    assert "A" in result
    assert "B" in result
    assert result["A"]["mean"] == pytest.approx(15.0)
    assert result["B"]["mean"] == pytest.approx(10.0)


def test_window_stats_batch_missing_signal_omitted():
    store = SignalStore()
    _inject(store, "A", [1.0])
    result = store.window_stats_batch(["A", "MISSING"], 60)
    assert "A" in result
    assert "MISSING" not in result


def test_window_stats_batch_empty_names():
    store = SignalStore()
    assert store.window_stats_batch([], 60) == {}


def test_window_stats_batch_all_outside_window():
    store = SignalStore()
    with store._lock:
        from collections import deque
        store.history["Z"] = deque([(time.time() - 999, 1.0)], maxlen=2000)
    result = store.window_stats_batch(["Z"], 1)
    assert result == {}


# ── 47.3 REST: single signal window ──────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed_signal(name, values):
    import opensdv.runtime as rt
    _inject(rt.signals, name, values)


def test_window_endpoint_200(client):
    _seed_signal("WIN_A", [1.0, 2.0, 3.0])
    r = client.get("/api/v1/can/signals/WIN_A/window?seconds=60")
    assert r.status_code == 200


def test_window_endpoint_returns_stats(client):
    _seed_signal("WIN_B", [10.0, 20.0, 30.0])
    r = client.get("/api/v1/can/signals/WIN_B/window?seconds=60")
    body = r.get_json()
    assert body["name"] == "WIN_B"
    assert "min" in body
    assert "max" in body
    assert "mean" in body
    assert "stddev" in body
    assert "count" in body
    assert "window_s" in body


def test_window_endpoint_unknown_signal_404(client):
    r = client.get("/api/v1/can/signals/NOPE_XYZ/window?seconds=10")
    assert r.status_code == 404


def test_window_endpoint_default_seconds(client):
    _seed_signal("WIN_C", [5.0])
    r = client.get("/api/v1/can/signals/WIN_C/window")
    assert r.status_code == 200
    assert r.get_json()["window_s"] == pytest.approx(10.0)


def test_window_endpoint_bad_seconds(client):
    r = client.get("/api/v1/can/signals/WIN_A/window?seconds=abc")
    assert r.status_code == 400


def test_window_endpoint_zero_seconds(client):
    r = client.get("/api/v1/can/signals/WIN_A/window?seconds=0")
    assert r.status_code == 400


def test_window_endpoint_negative_seconds(client):
    r = client.get("/api/v1/can/signals/WIN_A/window?seconds=-5")
    assert r.status_code == 400


# ── 47.4 REST: batch window ───────────────────────────────────────────────────

def test_batch_window_endpoint_200(client):
    _seed_signal("BW_A", [1.0, 2.0])
    _seed_signal("BW_B", [3.0, 4.0])
    r = client.get("/api/v1/can/signals/window?names=BW_A,BW_B&seconds=60")
    assert r.status_code == 200


def test_batch_window_endpoint_shape(client):
    _seed_signal("BW_C", [10.0, 20.0])
    r = client.get("/api/v1/can/signals/window?names=BW_C&seconds=60")
    body = r.get_json()
    assert "signals" in body
    assert "window_s" in body
    assert "BW_C" in body["signals"]


def test_batch_window_missing_signal_omitted(client):
    _seed_signal("BW_D", [5.0])
    r = client.get("/api/v1/can/signals/window?names=BW_D,MISSING_XYZ&seconds=60")
    body = r.get_json()
    assert "BW_D" in body["signals"]
    assert "MISSING_XYZ" not in body["signals"]


def test_batch_window_no_names_400(client):
    r = client.get("/api/v1/can/signals/window?seconds=10")
    assert r.status_code == 400


def test_batch_window_bad_seconds_400(client):
    r = client.get("/api/v1/can/signals/window?names=BW_A&seconds=bad")
    assert r.status_code == 400


def test_batch_window_zero_seconds_400(client):
    r = client.get("/api/v1/can/signals/window?names=BW_A&seconds=0")
    assert r.status_code == 400
