"""Round 79: channel message stats + node clone + node tx rate."""
import pytest


@pytest.fixture
def client():
    import opensdv.runtime as rt
    with rt.channels._lock:
        rt.channels._msg_stats.clear()
    from opensdv.web.app import create_app
    return create_app().test_client()


def _make_node(name="clone_src_79"):
    import opensdv.runtime as rt
    return rt.registry.create(name, tx_messages=[{"id": 0x100, "data": "0000000000000000",
                                                    "period_ms": 100}])


# ── 79.1 GET /can/channels/<name>/messages ────────────────────────────────────

def test_channel_messages_200(client):
    r = client.get("/api/v1/can/channels/vcan0/messages")
    assert r.status_code == 200


def test_channel_messages_structure(client):
    data = client.get("/api/v1/can/channels/vcan0/messages").get_json()
    assert "messages" in data
    assert "unique_ids" in data
    assert "channel" in data


def test_channel_messages_empty_initially(client):
    data = client.get("/api/v1/can/channels/vcan0/messages").get_json()
    assert data["unique_ids"] == 0
    assert data["messages"] == []


def test_channel_messages_tracks_dispatched_frames(client):
    import opensdv.runtime as rt
    rt.channels.dispatch({"id": 0x123, "data": "0000000000000000",
                           "time": 1.0, "channel": "vcan0"})
    data = client.get("/api/v1/can/channels/vcan0/messages").get_json()
    assert data["unique_ids"] >= 1
    ids = [m["id"] for m in data["messages"]]
    assert 0x123 in ids


def test_channel_messages_entry_fields(client):
    import opensdv.runtime as rt
    rt.channels.dispatch({"id": 0x200, "data": "0000000000000000",
                           "time": 1.0, "channel": "vcan0"})
    data = client.get("/api/v1/can/channels/vcan0/messages").get_json()
    msg = next((m for m in data["messages"] if m["id"] == 0x200), None)
    assert msg is not None
    assert "count" in msg
    assert "last_seen" in msg
    assert "id_hex" in msg


def test_channel_messages_count_increments(client):
    import opensdv.runtime as rt
    rt.channels.dispatch({"id": 0x300, "data": "0000000000000000",
                           "time": 1.0, "channel": "vcan0"})
    rt.channels.dispatch({"id": 0x300, "data": "0000000000000000",
                           "time": 1.1, "channel": "vcan0"})
    data = client.get("/api/v1/can/channels/vcan0/messages").get_json()
    msg = next((m for m in data["messages"] if m["id"] == 0x300), None)
    assert msg is not None
    assert msg["count"] >= 2


# ── 79.2 POST /can/nodes/<id>/clone ──────────────────────────────────────────

def test_clone_node_201(client):
    n = _make_node("clone_test_A")
    r = client.post(f"/api/v1/can/nodes/{n.id}/clone")
    assert r.status_code == 201


def test_clone_node_new_id(client):
    n = _make_node("clone_test_B")
    data = client.post(f"/api/v1/can/nodes/{n.id}/clone").get_json()
    assert data["id"] != n.id


def test_clone_node_default_name(client):
    n = _make_node("clone_test_C")
    data = client.post(f"/api/v1/can/nodes/{n.id}/clone").get_json()
    assert "copy" in data["name"]


def test_clone_node_custom_name(client):
    n = _make_node("clone_test_D")
    data = client.post(f"/api/v1/can/nodes/{n.id}/clone",
                       json={"name": "my_clone"}).get_json()
    assert data["name"] == "my_clone"


def test_clone_node_is_stopped(client):
    n = _make_node("clone_test_E")
    data = client.post(f"/api/v1/can/nodes/{n.id}/clone").get_json()
    assert data["status"] == "stopped"


def test_clone_node_unknown_404(client):
    r = client.post("/api/v1/can/nodes/no_such_node/clone")
    assert r.status_code == 404


def test_clone_node_in_registry(client):
    import opensdv.runtime as rt
    n = _make_node("clone_test_F")
    data = client.post(f"/api/v1/can/nodes/{n.id}/clone").get_json()
    assert rt.registry.get(data["id"]) is not None


# ── 79.3 GET /can/nodes/<id>/rate ────────────────────────────────────────────

def test_node_rate_200(client):
    n = _make_node("rate_test_79")
    r = client.get(f"/api/v1/can/nodes/{n.id}/rate")
    assert r.status_code == 200


def test_node_rate_structure(client):
    n = _make_node("rate_fields_79")
    data = client.get(f"/api/v1/can/nodes/{n.id}/rate").get_json()
    for key in ("fps_now", "fps_peak", "total_sent", "window_s"):
        assert key in data, f"missing key: {key}"


def test_node_rate_initial_zero(client):
    n = _make_node("rate_zero_79")
    data = client.get(f"/api/v1/can/nodes/{n.id}/rate").get_json()
    assert data["fps_now"] == 0.0
    assert data["total_sent"] == 0


def test_node_rate_unknown_404(client):
    r = client.get("/api/v1/can/nodes/no_such_node/rate")
    assert r.status_code == 404
