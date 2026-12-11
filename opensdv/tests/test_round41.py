"""Round 41: node presets — save / load / remove / REST API."""
import time
import pytest

from opensdv.core.presets import PresetStore, _node_to_spec


# ── helpers ──────────────────────────────────────────────────────────────────

class _FakeNode:
    """Minimal stub that satisfies _node_to_spec / PresetStore.save."""
    def __init__(self, name="ECU1", role="ECU", channel="vcan0",
                 tx=None, rx=None, script=None):
        self._name = name
        self._role = role
        self._channel = channel
        self._tx = tx or []
        self._rx = rx or []
        self._script = script

    def to_dict(self):
        return {
            "name": self._name,
            "role": self._role,
            "channel": self._channel,
            "canfd": False,
            "auto_start": False,
            "tx_messages": self._tx,
            "rx_messages": self._rx,
            "script": self._script,
        }


# ── 41.1 _node_to_spec ────────────────────────────────────────────────────────

def test_node_to_spec_basic_fields():
    n = _FakeNode("ECU1", "ECU", "vcan0")
    spec = _node_to_spec(n)
    assert spec["name"] == "ECU1"
    assert spec["role"] == "ECU"
    assert spec["channel"] == "vcan0"
    assert spec["canfd"] is False
    assert spec["auto_start"] is False


def test_node_to_spec_raw_tx():
    tx = [{"id": "0x100", "data": "DEADBEEF", "period_ms": 100, "brs": False}]
    n = _FakeNode(tx=tx)
    spec = _node_to_spec(n)
    assert spec["tx_messages"][0]["id"] == "0x100"
    assert spec["tx_messages"][0]["data"] == "DEADBEEF"


def test_node_to_spec_dbc_tx():
    tx = [{"message": "EngineStatus", "signals": {"RPM": 3000}, "period_ms": 50, "brs": False}]
    n = _FakeNode(tx=tx)
    spec = _node_to_spec(n)
    assert spec["tx_messages"][0]["message"] == "EngineStatus"
    assert spec["tx_messages"][0]["signals"] == {"RPM": 3000}


def test_node_to_spec_includes_script():
    n = _FakeNode(script="def on_rx(i,d,c): pass")
    spec = _node_to_spec(n)
    assert spec["script"] == "def on_rx(i,d,c): pass"


def test_node_to_spec_no_script_is_none():
    n = _FakeNode()
    spec = _node_to_spec(n)
    assert spec["script"] is None


# ── 41.2 PresetStore core ─────────────────────────────────────────────────────

def test_save_and_get():
    store = PresetStore()
    n = _FakeNode("N1")
    preset = store.save("bench", [n])
    assert preset["name"] == "bench"
    assert len(preset["nodes"]) == 1
    got = store.get("bench")
    assert got is not None
    assert got["name"] == "bench"


def test_save_overwrites():
    store = PresetStore()
    store.save("s", [_FakeNode("A")])
    store.save("s", [_FakeNode("B"), _FakeNode("C")])
    assert len(store.get("s")["nodes"]) == 2


def test_list_all_empty():
    assert PresetStore().list_all() == []


def test_list_all_returns_summary():
    store = PresetStore()
    store.save("p1", [_FakeNode("X")])
    store.save("p2", [_FakeNode("Y"), _FakeNode("Z")])
    summaries = store.list_all()
    names = {s["name"] for s in summaries}
    assert names == {"p1", "p2"}
    assert next(s for s in summaries if s["name"] == "p2")["node_count"] == 2


def test_remove_existing():
    store = PresetStore()
    store.save("x", [_FakeNode()])
    assert store.remove("x") is True
    assert store.get("x") is None


def test_remove_missing():
    assert PresetStore().remove("nope") is False


def test_get_missing_returns_none():
    assert PresetStore().get("nope") is None


def test_save_empty_name_raises():
    store = PresetStore()
    with pytest.raises(ValueError):
        store.save("", [_FakeNode()])


def test_save_no_nodes_raises():
    store = PresetStore()
    with pytest.raises(ValueError):
        store.save("x", [])


def test_load_missing_raises_key_error():
    store = PresetStore()
    with pytest.raises(KeyError):
        store.load("nope", None)


def test_created_timestamp_is_recent():
    store = PresetStore()
    before = time.time()
    store.save("ts", [_FakeNode()])
    after = time.time()
    ts = store.get("ts")["created"]
    assert before <= ts <= after


# ── 41.3 REST API ─────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_list_presets_empty(client):
    import opensdv.runtime as rt
    rt.presets._presets.clear()
    r = client.get("/api/v1/can/presets")
    assert r.status_code == 200
    assert r.get_json()["presets"] == []


def test_save_preset_missing_name(client):
    r = client.post("/api/v1/can/presets", json={})
    assert r.status_code == 400


def test_save_preset_no_nodes_returns_400(client):
    import opensdv.runtime as rt
    rt.registry.nodes.clear()
    r = client.post("/api/v1/can/presets", json={"name": "empty"})
    assert r.status_code == 400


def test_get_preset_missing(client):
    r = client.get("/api/v1/can/presets/nosuchpreset")
    assert r.status_code == 404


def test_delete_preset_missing(client):
    r = client.delete("/api/v1/can/presets/nosuchpreset")
    assert r.status_code == 404


def test_load_preset_missing(client):
    r = client.post("/api/v1/can/presets/nosuchpreset/load")
    assert r.status_code == 404


def test_save_and_list_preset(client):
    import opensdv.runtime as rt
    rt.presets._presets.clear()
    rt.presets._presets["roundtrip"] = {
        "name": "roundtrip", "created": time.time(), "nodes": []}
    r = client.get("/api/v1/can/presets")
    names = [p["name"] for p in r.get_json()["presets"]]
    assert "roundtrip" in names


def test_delete_preset(client):
    import opensdv.runtime as rt
    rt.presets._presets["del-me"] = {"name": "del-me", "created": time.time(), "nodes": []}
    r = client.delete("/api/v1/can/presets/del-me")
    assert r.status_code == 204
    assert rt.presets.get("del-me") is None


def test_get_preset_returns_nodes(client):
    import opensdv.runtime as rt
    rt.presets._presets["has-nodes"] = {
        "name": "has-nodes", "created": time.time(),
        "nodes": [{"name": "ECU_A", "role": "ECU", "channel": "vcan0",
                   "canfd": False, "auto_start": False,
                   "tx_messages": [], "rx_messages": [], "script": None}]}
    r = client.get("/api/v1/can/presets/has-nodes")
    assert r.status_code == 200
    body = r.get_json()
    assert body["preset"]["name"] == "has-nodes"
    assert len(body["preset"]["nodes"]) == 1
