"""Round 61: signal stats reset — DELETE /can/signals/stats and /can/signals/<name>/stats."""
import time
import pytest
from opensdv.core.signals import SignalStore


# ── 61.1 SignalStore.reset_stats unit tests ───────────────────────────────────

def _store_with_data():
    """Return a SignalStore that has received some frames."""
    store = SignalStore()
    # Inject fake stats directly (simulating decoded frames)
    store._stats["RPM"] = {"min": 100.0, "max": 5000.0, "sum": 15000.0, "count": 10}
    store._stats["SPEED"] = {"min": 0.0, "max": 120.0, "sum": 600.0, "count": 20}
    store.latest["RPM"] = {"value": 1500.0, "unit": "rpm", "message": "M", "time": time.time()}
    store.latest["SPEED"] = {"value": 60.0, "unit": "km/h", "message": "M", "time": time.time()}
    return store


def test_reset_all_returns_count():
    store = _store_with_data()
    assert store.reset_stats() == 2


def test_reset_all_clears_stats():
    store = _store_with_data()
    store.reset_stats()
    assert store.signal_stats("RPM") is None
    assert store.signal_stats("SPEED") is None


def test_reset_all_preserves_latest():
    store = _store_with_data()
    store.reset_stats()
    assert "RPM" in store.latest
    assert store.latest["RPM"]["value"] == 1500.0


def test_reset_one_returns_1():
    store = _store_with_data()
    assert store.reset_stats("RPM") == 1


def test_reset_one_clears_only_that_signal():
    store = _store_with_data()
    store.reset_stats("RPM")
    assert store.signal_stats("RPM") is None
    assert store.signal_stats("SPEED") is not None


def test_reset_unknown_returns_0():
    store = _store_with_data()
    assert store.reset_stats("NONEXISTENT") == 0


def test_reset_empty_store_returns_0():
    store = SignalStore()
    assert store.reset_stats() == 0


# ── 61.2 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed_stats(client):
    """Inject stats into the runtime signal store via the test harness."""
    import opensdv.runtime as rt
    rt.signals._stats["RST_X"] = {"min": 1.0, "max": 9.0, "sum": 25.0, "count": 5}
    rt.signals._stats["RST_Y"] = {"min": 2.0, "max": 8.0, "sum": 30.0, "count": 6}
    rt.signals.latest["RST_X"] = {"value": 5.0, "unit": "", "message": "T", "time": time.time()}
    rt.signals.latest["RST_Y"] = {"value": 5.0, "unit": "", "message": "T", "time": time.time()}


def test_delete_all_stats_200(client):
    _seed_stats(client)
    r = client.delete("/api/v1/can/signals/stats")
    assert r.status_code == 200


def test_delete_all_stats_returns_count(client):
    import opensdv.runtime as rt
    rt.signals._stats.clear()
    _seed_stats(client)
    r = client.delete("/api/v1/can/signals/stats")
    data = r.get_json()
    assert data["reset"] >= 2


def test_delete_all_stats_makes_stats_unavailable(client):
    _seed_stats(client)
    client.delete("/api/v1/can/signals/stats")
    r = client.get("/api/v1/can/signals/RST_X/stats")
    assert r.status_code == 404


def test_delete_one_stats_200(client):
    _seed_stats(client)
    r = client.delete("/api/v1/can/signals/RST_X/stats")
    assert r.status_code == 200


def test_delete_one_stats_response_body(client):
    _seed_stats(client)
    r = client.delete("/api/v1/can/signals/RST_X/stats")
    assert r.get_json()["reset"] == "RST_X"


def test_delete_one_stats_other_unaffected(client):
    import opensdv.runtime as rt
    _seed_stats(client)
    client.delete("/api/v1/can/signals/RST_X/stats")
    st = rt.signals.signal_stats("RST_Y")
    assert st is not None


def test_delete_unknown_signal_stats_404(client):
    r = client.delete("/api/v1/can/signals/NO_SUCH_SIGNAL_XYZ/stats")
    assert r.status_code == 404


def _make_viewer_token(client):
    import secrets
    username = "viewer_61_" + secrets.token_hex(3)
    r = client.post("/api/v1/auth/users",
                    json={"username": username, "password": "a-long-enough-pw", "role": "viewer"})
    assert r.status_code == 201
    lr = client.post("/api/v1/auth/login",
                     json={"username": username, "password": "a-long-enough-pw"})
    return lr.get_json()["token"]


def test_delete_stats_requires_tester_role(client):
    """Viewer role must be rejected for stats reset."""
    viewer_token = _make_viewer_token(client)
    _seed_stats(client)
    r = client.delete("/api/v1/can/signals/stats",
                      headers={"Authorization": f"Bearer {viewer_token}"})
    assert r.status_code == 403
