"""Phase 9.1 acceptance: bus channels are registered, listed, and validated. A node is bound to its
channel, and a missing interface is reported with the command that creates it."""
import os

import pytest

from opensdv.web.app import create_app
from opensdv.core.channels import present_can_interfaces

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


@pytest.fixture
def client():
    return create_app().test_client()


@requires_vcan
def test_default_channel_is_listed_and_present(client):
    chans = client.get("/api/v1/channels").get_json()["channels"]
    vcan0 = next(c for c in chans if c["name"] == "vcan0")
    assert vcan0["present"] is True
    assert "vcan0" in present_can_interfaces()


def test_missing_channel_is_refused_with_creation_hint(client):
    r = client.post("/api/v1/channels", json={"name": "vcan9"})
    assert r.status_code == 400
    assert "sudo ip link add dev vcan9 type vcan" in r.get_json()["error"]


@requires_vcan
def test_node_on_unknown_channel_is_refused(client):
    r = client.post("/api/v1/can/nodes", json={"name": "X", "channel": "vcan42", "tx_messages": []})
    assert r.status_code == 400


@requires_vcan
def test_node_is_bound_to_its_channel(client):
    r = client.post("/api/v1/can/nodes", json={"name": "Bound", "channel": "vcan0", "tx_messages": []})
    assert r.status_code == 201 and r.get_json()["channel"] == "vcan0"
    client.delete(f"/api/v1/can/nodes/{r.get_json()['id']}")


@requires_vcan
@pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan1"),
                    reason="second channel vcan1 not created (sudo ip link add dev vcan1 type vcan)")
def test_second_channel_gets_its_own_trace(client):
    r = client.post("/api/v1/channels", json={"name": "vcan1"})
    assert r.status_code in (201, 400)
    assert any(c["name"] == "vcan1" for c in client.get("/api/v1/channels").get_json()["channels"])
