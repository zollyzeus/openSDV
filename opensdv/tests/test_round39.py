"""Round 39: node TX script hook — on_tick(index, data, ctx) -> bytes | None."""
import pytest

from opensdv.core.nodes import Node, _SUPPRESS, _compile_script


def _make_node():
    return Node("TxNode", "vcan0", tx_messages=[])


# ---- 39.1 set_script now accepts on_tick-only scripts -----------------------

def test_set_script_on_tick_only():
    n = _make_node()
    n.set_script("def on_tick(index, data, ctx): return data")
    assert callable(n._script_on_tick)
    assert n._script_on_rx is None


def test_set_script_on_rx_only():
    n = _make_node()
    n.set_script("def on_rx(can_id, data, ctx): pass")
    assert callable(n._script_on_rx)
    assert n._script_on_tick is None


def test_set_script_both_hooks():
    n = _make_node()
    src = "def on_rx(c,d,x): pass\ndef on_tick(i,d,x): return d"
    n.set_script(src)
    assert callable(n._script_on_rx)
    assert callable(n._script_on_tick)


def test_set_script_neither_hook_raises():
    n = _make_node()
    with pytest.raises(ValueError, match="on_rx"):
        n.set_script("x = 1")


def test_clear_script_clears_on_tick():
    n = _make_node()
    n.set_script("def on_tick(i, d, ctx): return d")
    n.clear_script()
    assert n._script_on_tick is None


# ---- 39.2 _call_script_on_tick behaviour ------------------------------------

def test_on_tick_returns_modified_bytes():
    n = _make_node()
    n.set_script("def on_tick(index, data, ctx): return bytes([0xAA, 0xBB])")
    result = n._call_script_on_tick(0, b"\x00\x00")
    assert result == bytes([0xAA, 0xBB])


def test_on_tick_returns_suppress_when_none():
    n = _make_node()
    n.set_script("def on_tick(index, data, ctx): return None")
    assert n._call_script_on_tick(0, b"\x00") is _SUPPRESS


def test_on_tick_returns_original_on_exception():
    n = _make_node()
    n.set_script("def on_tick(index, data, ctx): raise RuntimeError('oops')")
    original = b"\xde\xad"
    result = n._call_script_on_tick(0, original)
    assert result is original


def test_on_tick_returns_original_when_no_hook():
    n = _make_node()
    original = b"\x01\x02"
    assert n._call_script_on_tick(0, original) is original


def test_on_tick_receives_correct_index():
    captured = {}
    n = _make_node()
    n.set_script("""
def on_tick(index, data, ctx):
    captured['index'] = index
    return data
""")
    n._script_on_tick.__globals__["captured"] = captured
    n._call_script_on_tick(3, b"\x00")
    assert captured["index"] == 3


def test_on_tick_bytearray_accepted():
    n = _make_node()
    n.set_script("def on_tick(index, data, ctx): return bytearray([0x42])")
    result = n._call_script_on_tick(0, b"\x00")
    assert isinstance(result, bytes)
    assert result == bytes([0x42])


def test_on_tick_non_bytes_result_falls_back_to_original():
    n = _make_node()
    n.set_script("def on_tick(index, data, ctx): return 'bad'")
    original = b"\x01"
    assert n._call_script_on_tick(0, original) is original


# ---- 39.3 to_dict exposes on_tick presence ----------------------------------

def test_to_dict_script_field_after_on_tick_upload():
    n = _make_node()
    src = "def on_tick(i, d, ctx): return d"
    n.set_script(src)
    assert n.to_dict()["script"] == src


# ---- 39.4 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def node_id(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "TxHookNode", "tx_messages": []})
    assert r.status_code == 201
    return r.get_json()["id"]


def test_upload_on_tick_script(client, node_id):
    r = client.put(f"/api/v1/can/nodes/{node_id}/script",
                   json={"source": "def on_tick(i, d, ctx): return d"})
    assert r.status_code == 200


def test_upload_both_hooks(client, node_id):
    src = "def on_rx(c,d,x): pass\ndef on_tick(i,d,x): return d"
    r = client.put(f"/api/v1/can/nodes/{node_id}/script", json={"source": src})
    assert r.status_code == 200


def test_upload_neither_hook_rejected(client, node_id):
    r = client.put(f"/api/v1/can/nodes/{node_id}/script",
                   json={"source": "x = 42"})
    assert r.status_code == 400


def test_get_script_shows_on_tick(client, node_id):
    src = "def on_tick(i, d, ctx): return d"
    client.put(f"/api/v1/can/nodes/{node_id}/script", json={"source": src})
    r = client.get(f"/api/v1/can/nodes/{node_id}/script")
    assert r.get_json()["source"] == src
