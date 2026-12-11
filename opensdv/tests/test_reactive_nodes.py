"""Reactive CAN nodes: rx_messages handlers dispatch one-shot replies on the bus.

Verifies the full chain: a node's RX handler thread receives a frame, matches the ID,
and sends the configured response. Also checks project save/load round-trip for rx_messages.
"""
import json
import os
import time

import pytest

from opensdv.core import can_io
from opensdv.core.nodes import NodeRegistry

CHANNEL = "vcan0"
requires_vcan = pytest.mark.skipif(not os.path.isdir(f"/sys/class/net/{CHANNEL}"),
                                   reason="vcan0 not present")


@requires_vcan
def test_rx_handler_sends_reply_when_matching_id_arrives():
    """A node with rx_messages responds on vcan0 when it sees the configured CAN ID."""
    reg = NodeRegistry(CHANNEL)
    # responder: listens for 0x100, replies with 0x200
    responder = reg.create("Responder", tx_messages=[],
                           rx_messages=[{"id": 0x100, "respond": {"id": 0x200, "data": "aabbccdd"}}])
    responder.start()

    # A separate socket to send the stimulus and collect the reply.
    sock = can_io.open_socket(CHANNEL, recv_own=True, timeout=0.5, fd=True)
    try:
        sock.send(can_io.encode(0x100, b"\x01\x02"))
        deadline = time.time() + 3.0
        reply = None
        while time.time() < deadline:
            try:
                raw = sock.recv(can_io.RECV_SIZE)
                can_id, data = can_io.decode(raw)
                if can_id == 0x200:
                    reply = data
                    break
            except Exception:
                continue
    finally:
        sock.close()
        responder.stop()

    assert reply is not None, "reply frame 0x200 never appeared on vcan0"
    assert reply == bytes.fromhex("aabbccdd")


@requires_vcan
def test_rx_handler_does_not_reply_to_non_matching_id():
    """An rx_messages handler must not fire on unrelated IDs."""
    reg = NodeRegistry(CHANNEL)
    responder = reg.create("Selective", tx_messages=[],
                           rx_messages=[{"id": 0x300, "respond": {"id": 0x400, "data": "ff"}}])
    responder.start()

    sock = can_io.open_socket(CHANNEL, recv_own=True, timeout=0.3, fd=True)
    try:
        sock.send(can_io.encode(0x500, b"\x01"))  # wrong ID
        received_ids = set()
        deadline = time.time() + 0.6
        while time.time() < deadline:
            try:
                raw = sock.recv(can_io.RECV_SIZE)
                can_id, _ = can_io.decode(raw)
                received_ids.add(can_id)
            except Exception:
                pass
    finally:
        sock.close()
        responder.stop()

    assert 0x400 not in received_ids


@requires_vcan
def test_received_counter_increments_on_matching_frame():
    """node.received is incremented each time a matching rx frame arrives."""
    reg = NodeRegistry(CHANNEL)
    node = reg.create("Counter", tx_messages=[],
                      rx_messages=[{"id": 0x111}])  # no respond, just count
    node.start()

    sock = can_io.open_socket(CHANNEL, recv_own=False, timeout=0.3, fd=True)
    try:
        for _ in range(3):
            sock.send(can_io.encode(0x111, b"\x00"))
            time.sleep(0.05)
    finally:
        sock.close()
    time.sleep(0.2)  # let the RX thread process
    node.stop()

    assert node.received == 3


def test_rx_messages_round_trips_through_to_dict():
    """to_dict() serialises rx_messages in the same format _prepare_rx() accepts."""
    reg = NodeRegistry(CHANNEL)
    node = reg.create("Echo", tx_messages=[],
                      rx_messages=[{"id": 0x123, "respond": {"id": 0x456, "data": "deadbeef"}}])
    d = node.to_dict()
    assert len(d["rx_messages"]) == 1
    rx = d["rx_messages"][0]
    assert rx["id"] == 0x123
    assert rx["respond"]["id"] == 0x456
    assert rx["respond"]["data"] == "deadbeef"


def test_rx_messages_project_save_load():
    """rx_messages round-trips through export_project / import_project."""
    from unittest.mock import MagicMock
    import opensdv.project as project
    from opensdv.core.faults import FaultInjector

    reg = NodeRegistry(CHANNEL)
    reg.create("Responder", tx_messages=[],
               rx_messages=[{"id": 0x100, "respond": {"id": 0x200, "data": "aabb"}}])

    vecu_mgr = MagicMock()
    vecu_mgr.ecus = {}
    vecu_mgr.store.all.return_value = []
    dbcs_mock = MagicMock(); dbcs_mock.databases = {}
    scripts_mock = MagicMock(); scripts_mock.scripts = {}
    injector = FaultInjector()

    doc = project.export_project("rx-test", vecus=vecu_mgr, registry=reg,
                                 dbcs=dbcs_mock, binaries=vecu_mgr.store,
                                 scripts=scripts_mock, injector=injector)
    node_docs = doc["can_nodes"]
    assert len(node_docs) == 1
    assert node_docs[0]["rx_messages"][0]["id"] == 0x100
    assert node_docs[0]["rx_messages"][0]["respond"]["id"] == 0x200

    # Re-import: the new registry should recreate the node with rx_messages intact.
    reg2 = NodeRegistry(CHANNEL)
    vecu_mgr2 = MagicMock(); vecu_mgr2.ecus = {}; vecu_mgr2.store.all.return_value = []
    project.import_project(doc, vecus=vecu_mgr2, registry=reg2, dbcs=dbcs_mock,
                           binaries=vecu_mgr2.store, scripts=scripts_mock, injector=injector)
    node2 = next(iter(reg2.nodes.values()))
    assert node2._rx_specs[0]["match_id"] == 0x100
    assert node2._rx_specs[0]["respond"]["id"] == 0x200
