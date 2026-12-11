"""Rounds 156-160: Signals — peak hold, watch list, rate, statistics, bulk rename."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


import time as _time
from collections import deque


def _inject_signal_store(sig_store, name, value=42.0):
    """Directly write a signal into the store, updating latest/history/stats."""
    ts = _time.time()
    with sig_store._lock:
        sig_store.latest[name] = {"value": value, "unit": "", "message": "test", "time": ts}
        sig_store.history.setdefault(name, deque(maxlen=2000)).append((ts, value))
        st = sig_store._stats.get(name)
        if st is None:
            sig_store._stats[name] = {"min": value, "max": value, "sum": value, "count": 1}
        else:
            if value < st["min"]:
                st["min"] = value
            if value > st["max"]:
                st["max"] = value
            st["sum"] += value
            st["count"] += 1


# ── Round 156: signal peak ────────────────────────────────────────────────────

def test_peak_signal_not_found(client):
    r = client.get("/api/v1/can/signals/NoSuchSignal156/peak")
    assert r.status_code == 404


def test_peak_after_inject(client):
    from opensdv.runtime import signals as sig_store
    _inject_signal_store(sig_store, "PeakTest156", 99.0)
    r = client.get("/api/v1/can/signals/PeakTest156/peak")
    assert r.status_code == 200


def test_peak_reset_unknown(client):
    r = client.delete("/api/v1/can/signals/NoSuchSignal156/peak")
    assert r.status_code == 404


def test_peak_shape_when_data(client):
    from opensdv.runtime import signals as sig_store
    name = "PeakShape156"
    _inject_signal_store(sig_store, name, 10.0)
    _inject_signal_store(sig_store, name, 20.0)
    r = client.get(f"/api/v1/can/signals/{name}/peak")
    assert r.status_code == 200
    data = r.get_json()
    assert "min" in data and "max" in data
    assert data["min"] <= data["max"]


def test_peak_reset_clears_stats(client):
    from opensdv.runtime import signals as sig_store
    name = "PeakReset156"
    _inject_signal_store(sig_store, name, 5.0)
    r = client.delete(f"/api/v1/can/signals/{name}/peak")
    assert r.status_code == 200
    assert r.get_json()["reset"] is True


# ── Round 157: signal watch list ─────────────────────────────────────────────

def test_add_watch_returns_200(client):
    r = client.post("/api/v1/can/signals/watch",
                    json={"names": ["WatchMe157", "AlsoWatch157"]})
    assert r.status_code == 200


def test_add_watch_shows_in_list(client):
    client.post("/api/v1/can/signals/watch", json={"names": ["VisibleInList157"]})
    r = client.get("/api/v1/can/signals/watch")
    assert r.status_code == 200
    assert "VisibleInList157" in r.get_json()["watching"]


def test_remove_watch_unknown(client):
    r = client.delete("/api/v1/can/signals/watch/NonexistentWatch157")
    assert r.status_code == 404


def test_add_watch_empty_names(client):
    r = client.post("/api/v1/can/signals/watch", json={"names": []})
    assert r.status_code == 400


def test_watch_list_has_values_key(client):
    r = client.get("/api/v1/can/signals/watch")
    assert r.status_code == 200
    data = r.get_json()
    assert "watching" in data and "values" in data


# ── Round 158: signal rate of change ────────────────────────────────────────

def test_rate_unknown_signal(client):
    r = client.get("/api/v1/can/signals/NoSuchSignal158/rate")
    assert r.status_code == 404


def test_rate_returns_200_for_known(client):
    from opensdv.runtime import signals as sig_store
    name = "RateTest158"
    _inject_signal_store(sig_store, name, 0.0)
    r = client.get(f"/api/v1/can/signals/{name}/rate")
    assert r.status_code == 200


def test_rate_shape(client):
    from opensdv.runtime import signals as sig_store
    name = "RateShape158"
    _inject_signal_store(sig_store, name, 0.0)
    r = client.get(f"/api/v1/can/signals/{name}/rate")
    data = r.get_json()
    assert "rate" in data and "window_s" in data and "samples" in data


def test_rate_custom_window(client):
    from opensdv.runtime import signals as sig_store
    name = "RateWindow158"
    _inject_signal_store(sig_store, name, 0.0)
    r = client.get(f"/api/v1/can/signals/{name}/rate?window=10")
    assert r.status_code == 200
    assert r.get_json()["window_s"] == 10.0


# ── Round 159: signal statistics ─────────────────────────────────────────────

def test_statistics_unknown_signal(client):
    r = client.get("/api/v1/can/signals/NoSuchSignal159/statistics")
    assert r.status_code == 404


def test_statistics_returns_200_for_known(client):
    from opensdv.runtime import signals as sig_store
    name = "StatsTest159"
    _inject_signal_store(sig_store, name, 5.0)
    r = client.get(f"/api/v1/can/signals/{name}/statistics")
    assert r.status_code == 200


def test_statistics_shape(client):
    from opensdv.runtime import signals as sig_store
    name = "StatsShape159"
    for v in (1.0, 2.0, 3.0):
        _inject_signal_store(sig_store, name, v)
    r = client.get(f"/api/v1/can/signals/{name}/statistics")
    data = r.get_json()
    assert "min" in data and "max" in data and "mean" in data


def test_statistics_custom_window(client):
    from opensdv.runtime import signals as sig_store
    name = "StatsWindow159"
    _inject_signal_store(sig_store, name, 7.0)
    r = client.get(f"/api/v1/can/signals/{name}/statistics?window=60")
    assert r.status_code == 200


# ── Round 160: signal bulk rename ────────────────────────────────────────────

def test_rename_unknown_signal(client):
    r = client.post("/api/v1/can/signals/rename",
                    json={"renames": {"NoSuchOldName160": "NewName160"}})
    assert r.status_code == 200
    data = r.get_json()
    assert "NoSuchOldName160" in data["not_found"]


def test_rename_known_signal(client):
    from opensdv.runtime import signals as sig_store
    old_name = "OldSignalName160"
    new_name = "NewSignalName160"
    _inject_signal_store(sig_store, old_name, 42.0)
    r = client.post("/api/v1/can/signals/rename",
                    json={"renames": {old_name: new_name}})
    assert r.status_code == 200
    data = r.get_json()
    assert any(e["from"] == old_name for e in data["renamed"])


def test_rename_empty_renames(client):
    r = client.post("/api/v1/can/signals/rename", json={"renames": {}})
    assert r.status_code == 400


def test_rename_new_name_accessible(client):
    from opensdv.runtime import signals as sig_store
    old = "RenameOld160b"
    new = "RenameNew160b"
    _inject_signal_store(sig_store, old, 99.0)
    client.post("/api/v1/can/signals/rename", json={"renames": {old: new}})
    r = client.get("/api/v1/can/signals/known")
    names = r.get_json()["signals"]
    assert new in names
    assert old not in names
