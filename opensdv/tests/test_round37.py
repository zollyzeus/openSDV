"""Round 37: scriptable CAN nodes — on_rx handler uploaded as Python source."""
import pytest

from opensdv.core.nodes import Node, _compile_script, _ScriptCtx


# ---- 37.1 _compile_script ---------------------------------------------------

def test_compile_script_valid():
    ns = _compile_script("def on_rx(can_id, data, ctx): pass")
    assert callable(ns["on_rx"])


def test_compile_script_syntax_error():
    with pytest.raises(SyntaxError):
        _compile_script("def on_rx(: pass")


def test_compile_script_missing_on_rx():
    ns = _compile_script("x = 1")
    assert "on_rx" not in ns


# ---- 37.2 Node.set_script / clear_script ------------------------------------

def _make_node():
    return Node("TestNode", "vcan0", tx_messages=[])


def test_set_script_stores_source():
    n = _make_node()
    src = "def on_rx(can_id, data, ctx): pass"
    n.set_script(src)
    assert n._script_source == src


def test_set_script_stores_callable():
    n = _make_node()
    n.set_script("def on_rx(can_id, data, ctx): pass")
    assert callable(n._script_on_rx)


def test_set_script_missing_on_rx_raises():
    n = _make_node()
    with pytest.raises(ValueError, match="on_rx"):
        n.set_script("x = 42")


def test_set_script_syntax_error_raises():
    n = _make_node()
    with pytest.raises(SyntaxError):
        n.set_script("def on_rx(: bad")


def test_clear_script_removes_source():
    n = _make_node()
    n.set_script("def on_rx(can_id, data, ctx): pass")
    n.clear_script()
    assert n._script_source is None
    assert n._script_on_rx is None


def test_to_dict_includes_script_field():
    n = _make_node()
    src = "def on_rx(can_id, data, ctx): pass"
    n.set_script(src)
    assert n.to_dict()["script"] == src


def test_to_dict_script_none_when_not_set():
    assert _make_node().to_dict()["script"] is None


# ---- 37.3 _ScriptCtx --------------------------------------------------------

def test_ctx_log_calls_fn():
    msgs = []
    ctx = _ScriptCtx(lambda: None, msgs.append)
    ctx.log("hello from script")
    assert msgs == ["hello from script"]


def test_ctx_send_no_socket_is_noop():
    ctx = _ScriptCtx(lambda: None, lambda m: None)
    ctx.send(0x123, "deadbeef")  # no socket — must not raise


# ---- 37.4 on_rx invoked from _rx_loop (unit-level) --------------------------

def test_on_rx_called_with_correct_args():
    """_call_script_on_rx invokes on_rx with the right can_id and data."""
    received = []
    n = _make_node()
    n.set_script("""
def on_rx(can_id, data, ctx):
    received.append((can_id, data))
""")
    n._script_on_rx.__globals__["received"] = received
    n._call_script_on_rx(0x100, b"\xde\xad")
    assert received == [(0x100, b"\xde\xad")]


def test_on_rx_exception_does_not_propagate():
    """A crashing on_rx must not bubble up — _call_script_on_rx swallows exceptions."""
    n = _make_node()
    n.set_script("def on_rx(can_id, data, ctx): raise RuntimeError('boom')")
    try:
        n._call_script_on_rx(0x1, b"")
    except RuntimeError:
        pytest.fail("exception from on_rx must be swallowed by the node")


# ---- 37.5 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def node_id(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ScriptNode", "tx_messages": []})
    assert r.status_code == 201
    return r.get_json()["id"]


def test_upload_script(client, node_id):
    r = client.put(f"/api/v1/can/nodes/{node_id}/script",
                   json={"source": "def on_rx(can_id, data, ctx): pass"})
    assert r.status_code == 200
    assert r.get_json()["script_lines"] == 1


def test_upload_script_syntax_error(client, node_id):
    r = client.put(f"/api/v1/can/nodes/{node_id}/script",
                   json={"source": "def bad(:"})
    assert r.status_code == 400


def test_upload_script_missing_on_rx(client, node_id):
    r = client.put(f"/api/v1/can/nodes/{node_id}/script",
                   json={"source": "x = 1"})
    assert r.status_code == 400


def test_upload_script_empty_source(client, node_id):
    r = client.put(f"/api/v1/can/nodes/{node_id}/script",
                   json={"source": ""})
    assert r.status_code == 400


def test_get_script(client, node_id):
    src = "def on_rx(can_id, data, ctx): pass"
    client.put(f"/api/v1/can/nodes/{node_id}/script", json={"source": src})
    r = client.get(f"/api/v1/can/nodes/{node_id}/script")
    assert r.status_code == 200
    assert r.get_json()["source"] == src


def test_get_script_none_when_not_set(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/script")
    assert r.status_code == 200
    assert r.get_json()["source"] is None


def test_delete_script(client, node_id):
    client.put(f"/api/v1/can/nodes/{node_id}/script",
               json={"source": "def on_rx(can_id, data, ctx): pass"})
    r = client.delete(f"/api/v1/can/nodes/{node_id}/script")
    assert r.status_code == 204
    assert client.get(f"/api/v1/can/nodes/{node_id}/script").get_json()["source"] is None


def test_upload_script_unknown_node(client):
    r = client.put("/api/v1/can/nodes/badid/script",
                   json={"source": "def on_rx(c,d,x): pass"})
    assert r.status_code == 404


def test_script_shown_in_node_dict(client, node_id):
    src = "def on_rx(can_id, data, ctx): pass"
    client.put(f"/api/v1/can/nodes/{node_id}/script", json={"source": src})
    nodes = client.get("/api/v1/can/nodes").get_json()["nodes"]
    node = next(n for n in nodes if n["id"] == node_id)
    assert node["script"] == src


def test_script_requires_auth(client, node_id):
    from opensdv.web.app import create_app
    bare = create_app().test_client()
    r = bare.put(f"/api/v1/can/nodes/{node_id}/script",
                 json={"source": "def on_rx(c,d,x): pass"},
                 headers={"Authorization": "Bearer invalid"})
    assert r.status_code in (401, 403)
