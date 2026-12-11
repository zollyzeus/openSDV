"""Round 102: Preset diff/merge and traffic profile stats."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _save_preset(client, name, nodes=None):
    """Create real nodes then save a preset using their IDs."""
    node_specs = nodes or [{"name": f"ECU_{name}", "channel": "vcan0", "role": "ECU"}]
    node_ids = []
    for spec in node_specs:
        r = client.post("/api/v1/can/nodes", json=spec)
        assert r.status_code in (200, 201)
        node_ids.append(r.get_json()["id"])
    r = client.post("/api/v1/can/presets",
                    json={"name": name, "node_ids": node_ids})
    assert r.status_code in (200, 201)
    return name


def _make_traffic(client):
    r = client.post("/api/v1/can/traffic",
                    json={"id": "0x1A0", "data": "DEADBEEF", "rate_fps": 10,
                          "channel": "vcan0"})
    assert r.status_code in (200, 201)
    return r.get_json()["profile"]["profile_id"]


# ── 102.1 GET /can/presets/<name>/diff ───────────────────────────────────────

def test_preset_diff_200(client):
    _save_preset(client, "alpha", [{"name": "ECU_A1", "channel": "vcan0", "role": "ECU"}])
    _save_preset(client, "beta",  [{"name": "ECU_B1", "channel": "vcan0", "role": "ECU"}])
    r = client.get("/api/v1/can/presets/alpha/diff?compare=beta")
    assert r.status_code == 200


def test_preset_diff_has_keys(client):
    _save_preset(client, "p1", [{"name": "N_P1", "channel": "vcan0", "role": "ECU"}])
    _save_preset(client, "p2", [{"name": "N_P2", "channel": "vcan0", "role": "ECU"}])
    data = client.get("/api/v1/can/presets/p1/diff?compare=p2").get_json()
    assert "only_in_a" in data
    assert "only_in_b" in data
    assert "in_both" in data


def test_preset_diff_only_in_a(client):
    _save_preset(client, "pa", [{"name": "N_Shared", "channel": "vcan0", "role": "ECU"},
                                {"name": "N_OnlyA",  "channel": "vcan0", "role": "ECU"}])
    _save_preset(client, "pb", [{"name": "N_Shared", "channel": "vcan0", "role": "ECU"}])
    data = client.get("/api/v1/can/presets/pa/diff?compare=pb").get_json()
    names_a = [n["name"] for n in data["only_in_a"]]
    assert "N_OnlyA" in names_a


def test_preset_diff_missing_compare_400(client):
    _save_preset(client, "p_x", [{"name": "N_PX", "channel": "vcan0", "role": "ECU"}])
    r = client.get("/api/v1/can/presets/p_x/diff")
    assert r.status_code == 400


def test_preset_diff_404_unknown_preset(client):
    r = client.get("/api/v1/can/presets/no_such/diff?compare=also_none")
    assert r.status_code == 404


# ── 102.2 POST /can/presets/<name>/merge ─────────────────────────────────────

def test_preset_merge_200(client):
    _save_preset(client, "m_src", [{"name": "N_Msrc", "channel": "vcan0", "role": "ECU"}])
    _save_preset(client, "m_other", [{"name": "N_Moth", "channel": "vcan0", "role": "ECU"}])
    r = client.post("/api/v1/can/presets/m_src/merge",
                    json={"other": "m_other"})
    assert r.status_code == 200


def test_preset_merge_contains_both(client):
    _save_preset(client, "mg_a", [{"name": "N_MgA", "channel": "vcan0", "role": "ECU"}])
    _save_preset(client, "mg_b", [{"name": "N_MgB", "channel": "vcan0", "role": "ECU"}])
    data = client.post("/api/v1/can/presets/mg_a/merge",
                       json={"other": "mg_b"}).get_json()
    node_names = [n["name"] for n in data["nodes"]]
    assert "N_MgA" in node_names
    assert "N_MgB" in node_names


def test_preset_merge_to_target(client):
    _save_preset(client, "mt_a", [{"name": "N_MtA", "channel": "vcan0", "role": "ECU"}])
    _save_preset(client, "mt_b", [{"name": "N_MtB", "channel": "vcan0", "role": "ECU"}])
    data = client.post("/api/v1/can/presets/mt_a/merge",
                       json={"other": "mt_b", "target": "mt_merged"}).get_json()
    assert data["name"] == "mt_merged"


def test_preset_merge_missing_other_400(client):
    _save_preset(client, "me_x", [{"name": "N_MeX", "channel": "vcan0", "role": "ECU"}])
    r = client.post("/api/v1/can/presets/me_x/merge", json={})
    assert r.status_code == 400


def test_preset_merge_404(client):
    r = client.post("/api/v1/can/presets/no_such/merge",
                    json={"other": "also_none"})
    assert r.status_code == 404


# ── 102.3 GET /can/traffic/<id>/stats ────────────────────────────────────────

def test_traffic_stats_200(client):
    pid = _make_traffic(client)
    r = client.get(f"/api/v1/can/traffic/{pid}/stats")
    assert r.status_code == 200


def test_traffic_stats_404(client):
    r = client.get("/api/v1/can/traffic/no_such/stats")
    assert r.status_code == 404


def test_traffic_stats_has_fields(client):
    pid = _make_traffic(client)
    data = client.get(f"/api/v1/can/traffic/{pid}/stats").get_json()
    assert "profile_id" in data
    assert "channel" in data
    assert "stats" in data
