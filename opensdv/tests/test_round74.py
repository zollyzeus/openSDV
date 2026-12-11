"""Round 74: signal group update — PATCH /can/signals/groups/<id>."""
import pytest
from opensdv.core.signal_groups import SignalGroupStore


# ── 74.1 SignalGroupStore.update unit tests ───────────────────────────────────

def _grp(store, name="test", sigs=None):
    return store.add({"name": name, "signals": sigs or ["A", "B", "C"]})


def test_update_rename():
    store = SignalGroupStore()
    g = _grp(store)
    result = store.update(g["id"], {"name": "renamed"})
    assert result["name"] == "renamed"


def test_update_replace_signals():
    store = SignalGroupStore()
    g = _grp(store, sigs=["A", "B"])
    result = store.update(g["id"], {"signals": ["X", "Y", "Z"]})
    assert result["signals"] == ["X", "Y", "Z"]


def test_update_add_signals():
    store = SignalGroupStore()
    g = _grp(store, sigs=["A", "B"])
    result = store.update(g["id"], {"add": ["C", "D"]})
    assert "C" in result["signals"]
    assert "D" in result["signals"]
    assert "A" in result["signals"]


def test_update_remove_signals():
    store = SignalGroupStore()
    g = _grp(store, sigs=["A", "B", "C"])
    result = store.update(g["id"], {"remove": ["B"]})
    assert "B" not in result["signals"]
    assert "A" in result["signals"]


def test_update_add_deduplicates():
    store = SignalGroupStore()
    g = _grp(store, sigs=["A", "B"])
    result = store.update(g["id"], {"add": ["A", "C"]})
    assert result["signals"].count("A") == 1


def test_update_remove_all_raises():
    store = SignalGroupStore()
    g = _grp(store, sigs=["A"])
    with pytest.raises(ValueError, match="non-empty"):
        store.update(g["id"], {"remove": ["A"]})


def test_update_replace_empty_raises():
    store = SignalGroupStore()
    g = _grp(store)
    with pytest.raises(ValueError, match="non-empty"):
        store.update(g["id"], {"signals": []})


def test_update_empty_name_raises():
    store = SignalGroupStore()
    g = _grp(store)
    with pytest.raises(ValueError, match="empty"):
        store.update(g["id"], {"name": ""})


def test_update_unknown_returns_none():
    store = SignalGroupStore()
    assert store.update("bad_id", {"name": "x"}) is None


def test_update_no_patch_leaves_unchanged():
    store = SignalGroupStore()
    g = _grp(store, name="orig", sigs=["A", "B"])
    result = store.update(g["id"], {})
    assert result["name"] == "orig"
    assert result["signals"] == ["A", "B"]


# ── 74.2 REST endpoint ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _make(client, name="grp74", sigs=None):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": name, "signals": sigs or ["A", "B"]})
    return r.get_json()["id"]


def test_patch_group_200(client):
    gid = _make(client)
    r = client.patch(f"/api/v1/can/signals/groups/{gid}", json={"name": "new_name"})
    assert r.status_code == 200


def test_patch_group_rename_reflects(client):
    gid = _make(client)
    r = client.patch(f"/api/v1/can/signals/groups/{gid}", json={"name": "updated"})
    assert r.get_json()["name"] == "updated"


def test_patch_group_add_signals(client):
    gid = _make(client, sigs=["A"])
    r = client.patch(f"/api/v1/can/signals/groups/{gid}", json={"add": ["B", "C"]})
    sigs = r.get_json()["signals"]
    assert "B" in sigs and "C" in sigs


def test_patch_group_remove_signals(client):
    gid = _make(client, sigs=["A", "B", "C"])
    r = client.patch(f"/api/v1/can/signals/groups/{gid}", json={"remove": ["B"]})
    assert "B" not in r.get_json()["signals"]


def test_patch_group_replace_signals(client):
    gid = _make(client, sigs=["A", "B"])
    r = client.patch(f"/api/v1/can/signals/groups/{gid}", json={"signals": ["X"]})
    assert r.get_json()["signals"] == ["X"]


def test_patch_group_remove_all_400(client):
    gid = _make(client, sigs=["A"])
    r = client.patch(f"/api/v1/can/signals/groups/{gid}", json={"remove": ["A"]})
    assert r.status_code == 400


def test_patch_group_unknown_404(client):
    r = client.patch("/api/v1/can/signals/groups/bad_id", json={"name": "x"})
    assert r.status_code == 404
