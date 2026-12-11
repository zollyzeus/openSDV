"""Round 44: signal CSV replay — parse, inject, status, REST API."""
import time
import textwrap

import pytest

from opensdv.core.signal_replay import SignalReplay, _parse_csv
from opensdv.core.signals import SignalStore


# ── 44.1 _parse_csv ──────────────────────────────────────────────────────────

def _csv(*rows):
    header = "time,signal,value\n"
    return header + "\n".join(f"{t},{s},{v}" for t, s, v in rows)


def test_parse_csv_basic():
    rows = _parse_csv(_csv((1.0, "RPM", 1000), (2.0, "RPM", 2000)))
    assert len(rows) == 2
    assert rows[0] == (1.0, "RPM", 1000.0)
    assert rows[1] == (2.0, "RPM", 2000.0)


def test_parse_csv_sorted_by_time():
    rows = _parse_csv(_csv((5.0, "X", 1), (1.0, "X", 2), (3.0, "X", 3)))
    assert [r[0] for r in rows] == [1.0, 3.0, 5.0]


def test_parse_csv_skips_bad_rows():
    csv = "time,signal,value\n1.0,RPM,1000\nbad,row\n2.0,SPEED,50\n"
    rows = _parse_csv(csv)
    assert len(rows) == 2


def test_parse_csv_empty_returns_empty():
    assert _parse_csv("time,signal,value\n") == []


def test_parse_csv_no_header_returns_empty():
    assert _parse_csv("") == []


def test_parse_csv_strips_signal_whitespace():
    rows = _parse_csv("time,signal,value\n1.0, RPM ,3000\n")
    assert rows[0][1] == "RPM"


# ── 44.2 SignalReplay core ────────────────────────────────────────────────────

def test_initial_state_is_idle():
    sr = SignalReplay()
    assert sr.status()["state"] == "idle"


def test_start_raises_on_empty_csv():
    sr = SignalReplay()
    with pytest.raises(ValueError, match="no playable rows"):
        sr.start("time,signal,value\n")


def test_start_raises_on_zero_speed():
    sr = SignalReplay()
    with pytest.raises(ValueError):
        sr.start(_csv((1.0, "RPM", 1000)), speed=0)


def test_start_transitions_to_playing():
    sr = SignalReplay()
    sr.start(_csv((0.0, "RPM", 1000), (10.0, "RPM", 2000)), speed=1000.0)
    s = sr.status()
    assert s["state"] in ("playing", "done")
    assert s["total"] == 2
    sr.stop()


def test_stop_returns_to_idle():
    sr = SignalReplay()
    sr.start(_csv((0.0, "RPM", 1000), (60.0, "RPM", 2000)), speed=1.0)
    sr.stop()
    assert sr.status()["state"] == "idle"


def test_replay_injects_into_signal_store():
    store = SignalStore()
    sr = SignalReplay()
    # speed=1e6 so delays are ~0
    sr.start(_csv((0.0, "RPM", 3000.0), (0.001, "RPM", 4000.0)),
             speed=1e6, signals_store=store)
    sr._thread.join(timeout=3.0)
    with store._lock:
        val = store.latest.get("RPM")
    assert val is not None
    assert val["value"] == 4000.0
    assert val["message"] == "replay"


def test_replay_done_after_completion():
    sr = SignalReplay()
    sr.start(_csv((0.0, "A", 1.0), (0.001, "A", 2.0)), speed=1e6)
    sr._thread.join(timeout=3.0)
    assert sr.status()["state"] == "done"


def test_replay_sent_count():
    store = SignalStore()
    sr = SignalReplay()
    sr.start(_csv((0.0, "X", 1.0), (0.001, "X", 2.0), (0.002, "X", 3.0)),
             speed=1e6, signals_store=store)
    sr._thread.join(timeout=3.0)
    assert sr.status()["sent"] == 3


def test_replay_fires_emit_fn():
    emitted = []
    sr = SignalReplay()
    sr.start(_csv((0.0, "RPM", 1000.0), (0.001, "RPM", 2000.0)),
             speed=1e6, emit_fn=lambda ev, pl: emitted.append(ev))
    sr._thread.join(timeout=3.0)
    assert emitted.count("signal_update") == 2


def test_replay_updates_stats():
    store = SignalStore()
    sr = SignalReplay()
    sr.start(_csv((0.0, "TEMP", 20.0), (0.001, "TEMP", 80.0)), speed=1e6, signals_store=store)
    sr._thread.join(timeout=3.0)
    with store._lock:
        st = store._stats.get("TEMP")
    assert st["min"] == 20.0
    assert st["max"] == 80.0


# ── 44.3 REST ─────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_replay_status_idle(client):
    import opensdv.runtime as rt
    rt.signal_replay.stop()
    r = client.get("/api/v1/can/signals/replay/status")
    assert r.status_code == 200
    assert r.get_json()["status"]["state"] in ("idle", "done")


def test_replay_start_missing_csv(client):
    r = client.post("/api/v1/can/signals/replay", json={})
    assert r.status_code == 400


def test_replay_start_bad_csv(client):
    r = client.post("/api/v1/can/signals/replay", json={"csv": "time,signal,value\n"})
    assert r.status_code == 400


def test_replay_start_valid_csv(client):
    csv = "time,signal,value\n0.0,RPM,1000\n0.001,RPM,2000\n"
    r = client.post("/api/v1/can/signals/replay", json={"csv": csv, "speed": 1e6})
    assert r.status_code == 200
    body = r.get_json()
    assert body["status"]["total"] == 2


def test_replay_stop(client):
    import opensdv.runtime as rt
    csv = "time,signal,value\n0.0,RPM,1000\n60.0,RPM,2000\n"
    client.post("/api/v1/can/signals/replay", json={"csv": csv, "speed": 0.001})
    r = client.post("/api/v1/can/signals/replay/stop")
    assert r.status_code == 200
    assert r.get_json()["status"]["state"] in ("idle", "done")
