"""Round 71: known signals list — GET /can/signals/known."""
import time
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed(names):
    import opensdv.runtime as rt
    for n in names:
        rt.signals.latest[n] = {"value": 1.0, "unit": "V", "message": "T", "time": time.time()}


# ── 71.1 REST endpoint ────────────────────────────────────────────────────────

def test_known_signals_200(client):
    r = client.get("/api/v1/can/signals/known")
    assert r.status_code == 200


def test_known_signals_returns_list(client):
    data = client.get("/api/v1/can/signals/known").get_json()
    assert "signals" in data
    assert isinstance(data["signals"], list)


def test_known_signals_count_matches(client):
    import opensdv.runtime as rt
    rt.signals.latest.clear()
    _seed(["K_A", "K_B", "K_C"])
    data = client.get("/api/v1/can/signals/known").get_json()
    assert data["count"] >= 3
    assert data["count"] == len(data["signals"])


def test_known_signals_includes_seeded(client):
    _seed(["K_D", "K_E"])
    data = client.get("/api/v1/can/signals/known").get_json()
    assert "K_D" in data["signals"]
    assert "K_E" in data["signals"]


def test_known_signals_sorted(client):
    import opensdv.runtime as rt
    rt.signals.latest.clear()
    _seed(["ZZZ", "AAA", "MMM"])
    data = client.get("/api/v1/can/signals/known").get_json()
    names = data["signals"]
    assert names == sorted(names)


def test_known_signals_without_values_no_value_field(client):
    _seed(["K_F"])
    data = client.get("/api/v1/can/signals/known").get_json()
    # Without with_values, entries are plain strings
    assert all(isinstance(s, str) for s in data["signals"])


def test_known_signals_with_values_200(client):
    _seed(["K_G"])
    r = client.get("/api/v1/can/signals/known?with_values=true")
    assert r.status_code == 200


def test_known_signals_with_values_returns_dict(client):
    _seed(["K_H"])
    data = client.get("/api/v1/can/signals/known?with_values=true").get_json()
    assert isinstance(data["signals"], dict)
    assert "K_H" in data["signals"]


def test_known_signals_with_values_has_value_and_unit(client):
    _seed(["K_I"])
    data = client.get("/api/v1/can/signals/known?with_values=true").get_json()
    entry = data["signals"]["K_I"]
    assert "value" in entry
    assert "unit" in entry


def test_known_signals_empty_when_no_data(client):
    import opensdv.runtime as rt
    rt.signals.latest.clear()
    data = client.get("/api/v1/can/signals/known").get_json()
    assert data["signals"] == []
    assert data["count"] == 0
