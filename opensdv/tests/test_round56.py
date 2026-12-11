"""Round 56: batch signal query — POST /api/v1/can/signals/query."""
import time
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed(name, value=42.0):
    import opensdv.runtime as rt
    from collections import deque
    with rt.signals._lock:
        rt.signals.latest[name] = {"value": value, "unit": "", "message": "T", "time": time.time()}
        rt.signals.history.setdefault(name, deque(maxlen=2000)).append((time.time(), value))


# ── 56.1 happy path ───────────────────────────────────────────────────────────

def test_query_200(client):
    _seed("Q_RPM")
    r = client.post("/api/v1/can/signals/query", json={"names": ["Q_RPM"]})
    assert r.status_code == 200


def test_query_response_shape(client):
    _seed("Q_A")
    r = client.post("/api/v1/can/signals/query", json={"names": ["Q_A"]})
    body = r.get_json()
    assert "signals" in body
    assert "found" in body
    assert "requested" in body


def test_query_returns_seeded_signal(client):
    _seed("Q_B", 99.9)
    r = client.post("/api/v1/can/signals/query", json={"names": ["Q_B"]})
    body = r.get_json()
    assert "Q_B" in body["signals"]
    assert body["signals"]["Q_B"]["value"] == pytest.approx(99.9)


def test_query_multiple_signals(client):
    _seed("Q_C", 1.0)
    _seed("Q_D", 2.0)
    r = client.post("/api/v1/can/signals/query", json={"names": ["Q_C", "Q_D"]})
    body = r.get_json()
    assert "Q_C" in body["signals"]
    assert "Q_D" in body["signals"]


def test_query_found_count(client):
    _seed("Q_E")
    _seed("Q_F")
    r = client.post("/api/v1/can/signals/query",
                    json={"names": ["Q_E", "Q_F", "Q_MISSING"]})
    body = r.get_json()
    assert body["found"] == 2
    assert body["requested"] == 3


def test_query_missing_signal_omitted(client):
    r = client.post("/api/v1/can/signals/query",
                    json={"names": ["DEFINITELY_NOT_A_SIGNAL"]})
    body = r.get_json()
    assert "DEFINITELY_NOT_A_SIGNAL" not in body["signals"]
    assert body["found"] == 0


def test_query_all_missing(client):
    r = client.post("/api/v1/can/signals/query", json={"names": ["X1", "X2"]})
    assert r.status_code == 200
    assert r.get_json()["found"] == 0


# ── 56.2 validation ───────────────────────────────────────────────────────────

def test_query_missing_names_key(client):
    r = client.post("/api/v1/can/signals/query", json={})
    assert r.status_code == 400


def test_query_empty_names(client):
    r = client.post("/api/v1/can/signals/query", json={"names": []})
    assert r.status_code == 400


def test_query_names_not_list(client):
    r = client.post("/api/v1/can/signals/query", json={"names": "RPM"})
    assert r.status_code == 400


# ── 56.3 stale signal excluded ────────────────────────────────────────────────

def test_query_stale_signal_excluded(client):
    import opensdv.runtime as rt
    stale_time = time.time() - 9999
    with rt.signals._lock:
        rt.signals.latest["Q_STALE"] = {
            "value": 1.0, "unit": "", "message": "T", "time": stale_time}
    r = client.post("/api/v1/can/signals/query", json={"names": ["Q_STALE"]})
    body = r.get_json()
    assert "Q_STALE" not in body["signals"]
