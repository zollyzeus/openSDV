"""ARXML sender mapping: FRAME-PORT / COMMUNICATION-DIRECTION of each CAN frame triggering gives the sending and
receiving ECUs; creating a node for one ECU transmits only the frames that ECU sends."""
import io
import os
import time
from pathlib import Path

import pytest

from opensdv.core import arxml

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "comm_matrix_senders.arxml"
LEGACY = Path(__file__).resolve().parent.parent / "samples" / "comm_matrix.arxml"


def _frames(desc):
    return {f.name: f for f in desc.frames}


def test_sender_and_receiver_roles_per_frame():
    desc = arxml.parse(SAMPLE.read_text())
    assert desc.ecus == ["Engine_ECU", "Brake_ECU", "Dashboard_ECU"]
    assert desc.has_sender_mapping
    frames = _frames(desc)
    assert frames["EngineStatus_Trig"].senders == ["Engine_ECU"]
    assert frames["EngineStatus_Trig"].receivers == ["Dashboard_ECU"]
    assert frames["BrakeStatus_Trig"].senders == ["Brake_ECU"]
    assert frames["BrakeStatus_Trig"].receivers == ["Dashboard_ECU"]
    assert frames["EngineStatus_Trig"].sender == "Engine_ECU"


def test_sent_and_received_queries():
    desc = arxml.parse(SAMPLE.read_text())
    assert [f.name for f in desc.sent_by("Engine_ECU")] == ["EngineStatus_Trig"]
    assert [f.name for f in desc.sent_by("Brake_ECU")] == ["BrakeStatus_Trig"]
    assert desc.sent_by("Dashboard_ECU") == []
    assert [f.name for f in desc.received_by("Dashboard_ECU")] == ["EngineStatus_Trig", "BrakeStatus_Trig"]


def test_tx_messages_filtered_by_ecu():
    desc = arxml.parse(SAMPLE.read_text())
    assert [m["id"] for m in arxml.tx_messages(desc, ecu="Engine_ECU")] == [0x123]
    assert [m["id"] for m in arxml.tx_messages(desc, ecu="Brake_ECU")] == [0x456]
    assert arxml.tx_messages(desc, ecu="Dashboard_ECU") == []
    # without an ECU the old behaviour is kept: every frame
    assert [m["id"] for m in arxml.tx_messages(desc)] == [0x123, 0x456]


def test_summary_exposes_senders_and_receivers():
    summary = arxml.parse(SAMPLE.read_text()).summary()
    assert summary["has_sender_mapping"] is True
    by_name = {f["name"]: f for f in summary["frames"]}
    assert by_name["BrakeStatus_Trig"]["senders"] == ["Brake_ECU"]
    assert by_name["BrakeStatus_Trig"]["receivers"] == ["Dashboard_ECU"]


def test_legacy_sample_has_no_sender_mapping():
    desc = arxml.parse(LEGACY.read_text())
    assert not desc.has_sender_mapping
    assert all(f.senders == [] and f.receivers == [] for f in desc.frames)


def test_unresolvable_port_reference_is_ignored():
    text = SAMPLE.read_text().replace("/Comm/Brake_ECU/PT_CAN_Conn/BrakeStatus_Tx", "/Comm/Nope/PT_CAN_Conn/X")
    frames = _frames(arxml.parse(text))
    assert frames["BrakeStatus_Trig"].senders == []
    assert frames["BrakeStatus_Trig"].receivers == ["Dashboard_ECU"]


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _upload(client):
    r = client.post("/api/v1/arxml", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "senders.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["id"]


def test_endpoint_rejects_unknown_ecu_and_ecu_without_frames(client):
    aid = _upload(client)
    r = client.post(f"/api/v1/arxml/{aid}/nodes", json={"channel": "vcan0", "ecu": "Ghost_ECU"})
    assert r.status_code == 404
    r = client.post(f"/api/v1/arxml/{aid}/nodes", json={"channel": "vcan0", "ecu": "Dashboard_ECU"})
    assert r.status_code == 400


@pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")
def test_node_for_ecu_transmits_only_its_sent_frames_on_vcan0(client):
    from opensdv.runtime import channels, registry, trace
    channels.get("vcan0").start()
    aid = _upload(client)
    since = time.time()
    r = client.post(f"/api/v1/arxml/{aid}/nodes", json={"channel": "vcan0", "ecu": "Engine_ECU"})
    assert r.status_code == 201
    body = r.get_json()
    assert body["sends"] == ["0x123"]
    assert body["expected_rx"] == []  # Engine_ECU receives no frames in the sample
    node_id = body["id"]
    try:
        time.sleep(0.5)
        seen = {f["id"] for f in trace.tail(5000) if f["time"] >= since and f["channel"] == "vcan0"}
        assert 0x123 in seen
        assert 0x456 not in seen  # BrakeStatus is sent by Brake_ECU, never by Engine_ECU
    finally:
        registry.get(node_id).stop()
        registry.delete(node_id)
