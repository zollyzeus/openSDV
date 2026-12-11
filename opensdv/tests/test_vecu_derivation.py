"""vECU derivation: POST /api/v1/arxml/<id>/derive-vecu creates a vECU and a sender-aware CAN node for one ECU of
an uploaded ARXML, in one call. The ARXML supplies the node's traffic (sender mapping); the vECU's platform is
the MCU default (opensdv/targets/vecu.py MCU_DEFAULTS, the stm32f4_hello board) unless overridden. Nothing is
generated from the ARXML beyond that: no AUTOSAR BSW, RTE or OS configuration."""
import io
import os
import time
from pathlib import Path

import pytest

from opensdv.targets.vecu import MCU_DEFAULTS

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
SAMPLE = SAMPLES / "comm_matrix_senders.arxml"
ELF = SAMPLES / "stm32f4_hello" / "stm32f4_hello.elf"


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def binary_id():
    from opensdv.web.api_platform import manager
    return manager.store.add("stm32f4_hello.elf", ELF.read_bytes())["id"]


def _upload(client):
    r = client.post("/api/v1/arxml", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "senders.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["id"]


def _cleanup(vecu_id=None, node_id=None):
    from opensdv.runtime import registry
    from opensdv.web.api_platform import manager
    if node_id:
        registry.delete(node_id)
    if vecu_id:
        manager.delete(vecu_id)


def test_derive_creates_vecu_and_sender_node(client, binary_id):
    from opensdv.web.api_platform import manager
    aid = _upload(client)
    before = set(manager.ecus)
    r = client.post(f"/api/v1/arxml/{aid}/derive-vecu",
                    json={"ecu": "Engine_ECU", "binary_id": binary_id, "channel": "vcan0"})
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    vecu_id = body["vecu"]["id"]
    node_id = body["node"]["id"]
    try:
        assert set(manager.ecus) - before == {vecu_id}
        # vECU: MCU on the default board, not started (Renode is not launched by derivation)
        assert body["vecu"]["platform"] == "MCU"
        assert body["vecu"]["binary_id"] == binary_id
        assert body["vecu"]["config"]["board"] == MCU_DEFAULTS["board"]
        assert body["vecu"]["state"] == "stopped"
        # node: exactly the frames Engine_ECU sends per the ARXML (EngineStatus, 0x123), not more, not fewer
        assert [m["id"] for m in body["node"]["tx_messages"]] == [0x123]
        assert body["node"]["sends"] == ["0x123"]
        assert body["node"]["expected_rx"] == []  # Engine_ECU receives nothing in the sample
        assert body["derived"]["frames_sent"] == ["EngineStatus_Trig"]
        assert body["derived"]["frames_expected_rx"] == []
        assert "AUTOSAR BSW" in body["not_generated"]
        from opensdv.runtime import registry
        assert registry.get(node_id) is not None
    finally:
        _cleanup(vecu_id, node_id)


def test_derive_rejects_ecu_that_sends_nothing(client, binary_id):
    # Dashboard_ECU only receives frames; deriving a transmitting node for it is an error
    aid = _upload(client)
    r = client.post(f"/api/v1/arxml/{aid}/derive-vecu",
                    json={"ecu": "Dashboard_ECU", "binary_id": binary_id})
    assert r.status_code == 400
    assert "sends no frames" in r.get_json()["error"]


def test_derive_validation_creates_nothing(client, binary_id):
    from opensdv.web.api_platform import manager
    aid = _upload(client)
    before = set(manager.ecus)
    cases = [
        ({"binary_id": binary_id}, 400),                                   # missing ecu
        ({"ecu": "Engine_ECU"}, 400),                                      # missing binary_id
        ({"ecu": "Ghost_ECU", "binary_id": binary_id}, 404),               # ECU not in ARXML
        ({"ecu": "Engine_ECU", "binary_id": "nope"}, 404),                 # unknown binary
        ({"ecu": "Engine_ECU", "binary_id": binary_id,
          "platform_overrides": {"renode_script": "x"}}, 400),             # unsupported override key
        ({"ecu": "Engine_ECU", "binary_id": binary_id, "channel": "no_such_ch"}, 400),
    ]
    for payload, status in cases:
        r = client.post(f"/api/v1/arxml/{aid}/derive-vecu", json=payload)
        assert r.status_code == status, (payload, r.get_json())
    assert set(manager.ecus) == before  # nothing was created by the rejected calls


def test_unknown_arxml_is_404(client, binary_id):
    r = client.post("/api/v1/arxml/doesnotexist/derive-vecu", json={"ecu": "Engine_ECU", "binary_id": binary_id})
    assert r.status_code == 404


def test_platform_override_is_applied(client, binary_id):
    aid = _upload(client)
    board = "platforms/boards/custom_board.repl"
    r = client.post(f"/api/v1/arxml/{aid}/derive-vecu",
                    json={"ecu": "Engine_ECU", "binary_id": binary_id, "platform_overrides": {"board": board}})
    assert r.status_code == 201
    body = r.get_json()
    try:
        assert body["vecu"]["config"]["board"] == board
        assert body["vecu"]["config"]["uart"] == MCU_DEFAULTS["uart"]  # untouched keys keep the default
    finally:
        _cleanup(body["vecu"]["id"], body["node"]["id"])


@pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")
def test_derived_node_transmits_only_its_sent_frames_on_vcan0(client, binary_id):
    from opensdv.runtime import channels, trace
    channels.get("vcan0").start()
    aid = _upload(client)
    since = time.time()
    r = client.post(f"/api/v1/arxml/{aid}/derive-vecu",
                    json={"ecu": "Brake_ECU", "binary_id": binary_id, "channel": "vcan0"})
    assert r.status_code == 201
    body = r.get_json()
    try:
        time.sleep(0.5)
        seen = {f["id"] for f in trace.tail(5000) if f["time"] >= since and f["channel"] == "vcan0"}
        assert 0x456 in seen  # BrakeStatus, sent by Brake_ECU
        assert 0x123 not in seen  # EngineStatus belongs to Engine_ECU, not this derived node
    finally:
        _cleanup(body["vecu"]["id"], body["node"]["id"])
