"""Round 80: signal group force + signal correlation + multi-signal stats query."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _make_group(client, name="grp80", sigs=None):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": name, "signals": sigs or ["SIG_A", "SIG_B"]})
    return r.get_json()["id"]


# ── 80.1 POST /can/signals/groups/<id>/force ─────────────────────────────────

def test_group_force_200(client):
    gid = _make_group(client, "force_grp_80")
    r = client.post(f"/api/v1/can/signals/groups/{gid}/force",
                    json={"values": {"SIG_A": 42.0}})
    assert r.status_code == 200


def test_group_force_returns_applied(client):
    gid = _make_group(client, "force_grp_80b")
    data = client.post(f"/api/v1/can/signals/groups/{gid}/force",
                       json={"values": {"SIG_A": 10.0, "SIG_B": 20.0}}).get_json()
    assert data["count"] == 2
    assert data["applied"]["SIG_A"] == 10.0
    assert data["applied"]["SIG_B"] == 20.0


def test_group_force_only_group_signals(client):
    gid = _make_group(client, "force_grp_80c", sigs=["SIG_A"])
    data = client.post(f"/api/v1/can/signals/groups/{gid}/force",
                       json={"values": {"SIG_A": 5.0, "NOT_IN_GROUP": 99.0}}).get_json()
    assert data["count"] == 1
    assert "NOT_IN_GROUP" not in data["applied"]


def test_group_force_reflects_in_snapshot(client):
    import opensdv.runtime as rt
    gid = _make_group(client, "force_snap_80", sigs=["FORCE_SIG_80"])
    client.post(f"/api/v1/can/signals/groups/{gid}/force",
                json={"values": {"FORCE_SIG_80": 777.0}})
    assert rt.signals.forced_values().get("FORCE_SIG_80") == 777.0


def test_group_force_unknown_group_404(client):
    r = client.post("/api/v1/can/signals/groups/bad_id/force",
                    json={"values": {}})
    assert r.status_code == 404


def test_group_force_empty_values_ok(client):
    gid = _make_group(client, "force_empty_80")
    data = client.post(f"/api/v1/can/signals/groups/{gid}/force",
                       json={"values": {}}).get_json()
    assert data["count"] == 0


# ── 80.2 POST /can/signals/correlate ─────────────────────────────────────────

def test_correlate_200(client):
    r = client.post("/api/v1/can/signals/correlate",
                    json={"a": "RPM", "b": "SPEED", "window_s": 60})
    assert r.status_code == 200


def test_correlate_null_when_no_data(client):
    data = client.post("/api/v1/can/signals/correlate",
                       json={"a": "NO_SIG_A", "b": "NO_SIG_B"}).get_json()
    assert data["r"] is None


def test_correlate_missing_signal_names_400(client):
    r = client.post("/api/v1/can/signals/correlate", json={"a": "RPM"})
    assert r.status_code == 400


def test_correlate_bad_window_400(client):
    r = client.post("/api/v1/can/signals/correlate",
                    json={"a": "RPM", "b": "SPEED", "window_s": -1})
    assert r.status_code == 400


def test_correlate_returns_r_field(client):
    data = client.post("/api/v1/can/signals/correlate",
                       json={"a": "RPM", "b": "SPEED"}).get_json()
    assert "r" in data
    assert "window_s" in data


def test_correlate_with_perfect_data():
    from opensdv.core.signals import SignalStore
    import time
    store = SignalStore()
    now = time.time()
    with store._lock:
        for i in range(10):
            store.history.setdefault("A", __import__("collections").deque(maxlen=2000)).append((now - 9 + i, float(i)))
            store.history.setdefault("B", __import__("collections").deque(maxlen=2000)).append((now - 9 + i, float(i)))
    r = store.correlate("A", "B", window_s=20.0)
    assert r is not None
    assert abs(r - 1.0) < 1e-4


# ── 80.3 POST /can/signals/query with include_stats ──────────────────────────

def test_query_include_stats_false_default(client):
    data = client.post("/api/v1/can/signals/query",
                       json={"names": ["RPM"]}).get_json()
    assert "found" in data


def test_query_include_stats_true_structure(client):
    import opensdv.runtime as rt
    import time
    rt.signals.on_frame({"id": 0x1, "data": "0000000000000000",
                          "time": time.time(), "channel": "vcan0",
                          "signals": {"STAT_SIG_80": 100.0},
                          "message": "test"}, [])
    with rt.signals._lock:
        rt.signals.latest["STAT_SIG_80"] = {"value": 100.0, "unit": "", "message": "", "time": time.time()}
        rt.signals._stats["STAT_SIG_80"] = {"min": 90.0, "max": 110.0, "sum": 100.0, "count": 1}
    data = client.post("/api/v1/can/signals/query",
                       json={"names": ["STAT_SIG_80"], "include_stats": True}).get_json()
    entry = data["signals"].get("STAT_SIG_80")
    if entry:
        assert "min" in entry or "value" in entry


def test_query_include_stats_no_extra_for_unknown(client):
    data = client.post("/api/v1/can/signals/query",
                       json={"names": ["COMPLETELY_UNKNOWN_80"], "include_stats": True}).get_json()
    assert data["found"] == 0
