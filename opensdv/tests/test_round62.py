"""Round 62: signal groups — named collections of signals with snapshot endpoint."""
import pytest
from opensdv.core.signal_groups import SignalGroupStore


# ── 62.1 SignalGroupStore unit tests ─────────────────────────────────────────

def test_add_returns_group():
    store = SignalGroupStore()
    g = store.add({"name": "powertrain", "signals": ["RPM", "SPEED"]})
    assert g["id"].startswith("grp_")
    assert g["name"] == "powertrain"
    assert g["signals"] == ["RPM", "SPEED"]


def test_add_missing_name_raises():
    store = SignalGroupStore()
    with pytest.raises(ValueError, match="name"):
        store.add({"signals": ["RPM"]})


def test_add_missing_signals_raises():
    store = SignalGroupStore()
    with pytest.raises(ValueError, match="signals"):
        store.add({"name": "g"})


def test_add_empty_signals_raises():
    store = SignalGroupStore()
    with pytest.raises(ValueError, match="non-empty"):
        store.add({"name": "g", "signals": []})


def test_get_returns_group():
    store = SignalGroupStore()
    g = store.add({"name": "body", "signals": ["DOOR", "LIGHT"]})
    assert store.get(g["id"]) is not None
    assert store.get(g["id"])["name"] == "body"


def test_get_unknown_returns_none():
    store = SignalGroupStore()
    assert store.get("bad_id") is None


def test_remove_returns_true():
    store = SignalGroupStore()
    g = store.add({"name": "x", "signals": ["A"]})
    assert store.remove(g["id"]) is True


def test_remove_unknown_returns_false():
    store = SignalGroupStore()
    assert store.remove("bad_id") is False


def test_list_all_returns_all():
    store = SignalGroupStore()
    store.add({"name": "a", "signals": ["X"]})
    store.add({"name": "b", "signals": ["Y"]})
    assert len(store.list_all()) == 2


# ── 62.2 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_post_group_201(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp_test", "signals": ["RPM", "SPEED"]})
    assert r.status_code == 201


def test_post_group_returns_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp_test2", "signals": ["RPM"]})
    data = r.get_json()
    assert "id" in data
    assert data["name"] == "grp_test2"


def test_post_group_missing_name_400(client):
    r = client.post("/api/v1/can/signals/groups", json={"signals": ["RPM"]})
    assert r.status_code == 400


def test_post_group_empty_signals_400(client):
    r = client.post("/api/v1/can/signals/groups", json={"name": "g", "signals": []})
    assert r.status_code == 400


def test_get_groups_200(client):
    r = client.get("/api/v1/can/signals/groups")
    assert r.status_code == 200
    assert "groups" in r.get_json()


def test_get_group_by_id_200(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp_get", "signals": ["A"]})
    gid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/can/signals/groups/{gid}")
    assert r2.status_code == 200
    assert r2.get_json()["id"] == gid


def test_get_group_unknown_404(client):
    r = client.get("/api/v1/can/signals/groups/bad_id")
    assert r.status_code == 404


def test_delete_group_204(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "del_me", "signals": ["X"]})
    gid = r.get_json()["id"]
    assert client.delete(f"/api/v1/can/signals/groups/{gid}").status_code == 204


def test_delete_group_unknown_404(client):
    assert client.delete("/api/v1/can/signals/groups/bad_id").status_code == 404


def test_group_snapshot_200(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "snap_grp", "signals": ["RPM", "SPEED"]})
    gid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/can/signals/groups/{gid}/snapshot")
    assert r2.status_code == 200
    data = r2.get_json()
    assert data["group_id"] == gid
    assert "signals" in data


def test_group_snapshot_unknown_404(client):
    r = client.get("/api/v1/can/signals/groups/bad_id/snapshot")
    assert r.status_code == 404


def test_group_snapshot_empty_when_no_signals(client):
    """Snapshot for a group with no live signals returns empty dict (not an error)."""
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "empty_snap", "signals": ["NO_SUCH_SIG_XYZ"]})
    gid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/can/signals/groups/{gid}/snapshot")
    assert r2.status_code == 200
    assert r2.get_json()["signals"] == {}
