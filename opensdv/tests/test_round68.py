"""Round 68: signal group stats — GET /can/signals/groups/<id>/stats."""
import time
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed_stats(names):
    import opensdv.runtime as rt
    for name in names:
        rt.signals._stats[name] = {"min": 1.0, "max": 9.0, "sum": 25.0, "count": 5}
        rt.signals.latest[name] = {"value": 5.0, "unit": "", "message": "T", "time": time.time()}


def _make_group(client, signals):
    import secrets
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "stats_grp_" + secrets.token_hex(3), "signals": signals})
    return r.get_json()["id"]


# ── 68.1 REST endpoint ────────────────────────────────────────────────────────

def test_group_stats_200(client):
    _seed_stats(["GS_A", "GS_B"])
    gid = _make_group(client, ["GS_A", "GS_B"])
    r = client.get(f"/api/v1/can/signals/groups/{gid}/stats")
    assert r.status_code == 200


def test_group_stats_contains_both_signals(client):
    _seed_stats(["GS_C", "GS_D"])
    gid = _make_group(client, ["GS_C", "GS_D"])
    data = client.get(f"/api/v1/can/signals/groups/{gid}/stats").get_json()
    assert "GS_C" in data["signals"]
    assert "GS_D" in data["signals"]


def test_group_stats_fields_present(client):
    _seed_stats(["GS_E"])
    gid = _make_group(client, ["GS_E"])
    data = client.get(f"/api/v1/can/signals/groups/{gid}/stats").get_json()
    st = data["signals"]["GS_E"]
    assert "min" in st and "max" in st and "mean" in st and "count" in st


def test_group_stats_correct_values(client):
    import opensdv.runtime as rt
    rt.signals._stats["GS_F"] = {"min": 2.0, "max": 8.0, "sum": 30.0, "count": 6}
    rt.signals.latest["GS_F"] = {"value": 5.0, "unit": "", "message": "T", "time": time.time()}
    gid = _make_group(client, ["GS_F"])
    data = client.get(f"/api/v1/can/signals/groups/{gid}/stats").get_json()
    st = data["signals"]["GS_F"]
    assert st["min"] == 2.0
    assert st["max"] == 8.0
    assert st["count"] == 6
    assert abs(st["mean"] - 5.0) < 0.001


def test_group_stats_signal_without_data_omitted(client):
    gid = _make_group(client, ["NO_DATA_SIG_ABC"])
    data = client.get(f"/api/v1/can/signals/groups/{gid}/stats").get_json()
    assert data["signals"] == {}


def test_group_stats_group_id_in_response(client):
    _seed_stats(["GS_G"])
    gid = _make_group(client, ["GS_G"])
    data = client.get(f"/api/v1/can/signals/groups/{gid}/stats").get_json()
    assert data["group_id"] == gid


def test_group_stats_unknown_group_404(client):
    r = client.get("/api/v1/can/signals/groups/bad_id/stats")
    assert r.status_code == 404


def test_group_stats_partial_coverage(client):
    """A group with mixed known/unknown signals returns only the known ones."""
    _seed_stats(["GS_H"])
    gid = _make_group(client, ["GS_H", "UNKNOWN_XYZ"])
    data = client.get(f"/api/v1/can/signals/groups/{gid}/stats").get_json()
    assert "GS_H" in data["signals"]
    assert "UNKNOWN_XYZ" not in data["signals"]
