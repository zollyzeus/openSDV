"""Round 65: signal history export — /can/signals/<name>/history and group history."""
import time
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed_history(name="HIST_SIG"):
    """Inject history into the runtime signal store."""
    import opensdv.runtime as rt
    from collections import deque
    with rt.signals._lock:
        rt.signals.history[name] = deque(
            [(time.time() - i * 0.1, float(100 - i)) for i in range(20)],
            maxlen=2000
        )
        rt.signals.latest[name] = {"value": 100.0, "unit": "rpm", "message": "M", "time": time.time()}


# ── 65.1 Single signal history ───────────────────────────────────────────────

def test_signal_history_200(client):
    _seed_history()
    r = client.get("/api/v1/can/signals/HIST_SIG/history")
    assert r.status_code == 200


def test_signal_history_returns_points(client):
    _seed_history()
    r = client.get("/api/v1/can/signals/HIST_SIG/history")
    data = r.get_json()
    assert data["name"] == "HIST_SIG"
    assert isinstance(data["points"], list)
    assert len(data["points"]) == 20


def test_signal_history_limit_respected(client):
    _seed_history()
    r = client.get("/api/v1/can/signals/HIST_SIG/history?limit=5")
    data = r.get_json()
    assert len(data["points"]) == 5


def test_signal_history_point_has_t_and_v(client):
    _seed_history()
    r = client.get("/api/v1/can/signals/HIST_SIG/history")
    pt = r.get_json()["points"][0]
    assert "t" in pt and "v" in pt


def test_signal_history_unknown_404(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_SIG_XYZ/history")
    assert r.status_code == 404


# ── 65.2 Group history ────────────────────────────────────────────────────────

def _make_group(client, signals):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "hist_grp", "signals": signals})
    return r.get_json()["id"]


def test_group_history_200(client):
    _seed_history("GH_A")
    _seed_history("GH_B")
    gid = _make_group(client, ["GH_A", "GH_B"])
    r = client.get(f"/api/v1/can/signals/groups/{gid}/history")
    assert r.status_code == 200


def test_group_history_contains_both_signals(client):
    _seed_history("GH_C")
    _seed_history("GH_D")
    gid = _make_group(client, ["GH_C", "GH_D"])
    r = client.get(f"/api/v1/can/signals/groups/{gid}/history")
    data = r.get_json()
    assert "GH_C" in data["signals"]
    assert "GH_D" in data["signals"]


def test_group_history_limit_applied(client):
    _seed_history("GH_E")
    gid = _make_group(client, ["GH_E"])
    r = client.get(f"/api/v1/can/signals/groups/{gid}/history?limit=3")
    data = r.get_json()
    assert len(data["signals"]["GH_E"]) == 3


def test_group_history_unknown_group_404(client):
    r = client.get("/api/v1/can/signals/groups/bad_id/history")
    assert r.status_code == 404


def test_group_history_signal_without_data_omitted(client):
    """Signals in the group with no history are omitted from the result (not an error)."""
    gid = _make_group(client, ["NO_DATA_SIG_XYZ"])
    r = client.get(f"/api/v1/can/signals/groups/{gid}/history")
    assert r.status_code == 200
    assert r.get_json()["signals"] == {}


def test_group_history_group_id_in_response(client):
    _seed_history("GH_F")
    gid = _make_group(client, ["GH_F"])
    r = client.get(f"/api/v1/can/signals/groups/{gid}/history")
    assert r.get_json()["group_id"] == gid
