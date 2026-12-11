"""Phase 9.6 and 9.7 acceptance: fault confinement (error-passive, bus-off, recovery) stops and resumes a
node's transmission on vcan0; CAN FD frames with BRS round-trip through the bus and the trace; extended
IDs encode correctly; multi-signal history for graphs."""
import os
import time

import pytest

from opensdv.core import can_io
from opensdv.core.errors import ACTIVE, BUS_OFF, PASSIVE, FaultConfinement
from opensdv.runtime import channels, registry, signals, trace
from opensdv.web.app import create_app

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


def test_counter_rules_passive_busoff_and_recovery():
    fc = FaultConfinement()
    fc.tx_error(16)                       # 16 * 8 = 128
    assert fc.state == PASSIVE
    fc.tx_error(16)                       # 256
    assert fc.state == BUS_OFF
    fc.tx_error(5)                        # no effect once bus-off
    assert fc.tec == 256
    fc.recover()
    assert fc.state == ACTIVE and fc.tec == 0


def test_successful_transmission_reduces_the_counter():
    fc = FaultConfinement()
    fc.tx_error(2)                        # 16
    for _ in range(10):
        fc.tx_ok()
    assert fc.tec == 6 and fc.state == ACTIVE


def test_extended_ids_round_trip():
    raw = can_io.encode(0x18FEF100, bytes(2))
    assert can_io.decode(raw)[0] == 0x18FEF100


def test_fd_frame_encoding_pads_to_valid_lengths():
    raw = can_io.encode_fd(0x123, bytes(range(12)), brs=True)
    cid, data, flags = can_io.decode_full(raw)
    assert cid == 0x123 and data == bytes(range(12)) and flags & can_io.CANFD_BRS
    assert len(can_io.decode_full(can_io.encode_fd(0x1, bytes(9)))[1]) == 12  # 9 bytes pad to 12
    with pytest.raises(ValueError):
        can_io.encode_fd(0x1, bytes(65))


@pytest.fixture
def client():
    return create_app().test_client()


@requires_vcan
def test_bus_off_node_stops_transmitting_until_recovered(client):
    channels.get("vcan0").start()
    node = registry.create("Victim", [{"id": 0x321, "data": "0102", "period_ms": 10}])
    node.start()
    try:
        time.sleep(0.3)
        before = node.sent
        assert before > 5
        r = client.post(f"/api/v1/can/nodes/{node.id}/errors", json={"action": "tx_error", "count": 32})
        assert r.status_code == 200 and r.get_json()["errors"]["state"] == BUS_OFF
        frozen = node.sent
        time.sleep(0.3)
        assert node.sent - frozen <= 1          # at most one frame already in flight
        client.post(f"/api/v1/can/nodes/{node.id}/errors", json={"action": "recover"})
        resumed = node.sent
        time.sleep(0.3)
        assert node.sent - resumed > 5
    finally:
        node.stop()
        registry.delete(node.id)


@requires_vcan
def test_fd_frame_is_sent_and_shown_in_trace_as_fd(client):
    channels.get("vcan0").start()
    trace.frames.clear()
    r = client.post("/api/v1/can/send", json={"id": 0x2A0, "data": "00112233445566778899aabb", "fd": True, "brs": True})
    assert r.status_code == 200, r.get_json()
    deadline = time.time() + 2
    seen = None
    while time.time() < deadline and seen is None:
        seen = next((f for f in trace.tail(100) if f["id"] == 0x2A0), None)
        time.sleep(0.02)
    assert seen is not None and seen["fd"] is True and len(seen["data"]) == 24
    # BRS was decoded from the real kernel frame flags, not just echoed from the request body.
    assert seen["brs"] is True


@requires_vcan
def test_classic_frame_in_trace_has_brs_and_esi_false(client):
    """Classic frames carry neither bit; the trace must not report stale flags from an earlier FD frame."""
    channels.get("vcan0").start()
    trace.frames.clear()
    client.post("/api/v1/can/send", json={"id": 0x2A1, "data": "aabb"})
    deadline = time.time() + 2
    seen = None
    while time.time() < deadline and seen is None:
        seen = next((f for f in trace.tail(100) if f["id"] == 0x2A1), None)
        time.sleep(0.02)
    assert seen is not None and seen["fd"] is False
    assert seen["brs"] is False and seen["esi"] is False


@requires_vcan
def test_node_transmits_can_fd_when_payload_exceeds_classic_size(client):
    """A Node's periodic TX never supported CAN FD before - it always called the classic-only
    encode(). A raw tx_message with a >8-byte payload must now transmit as a real FD frame."""
    channels.get("vcan0").start()
    trace.frames.clear()
    node = registry.create("FdNode", [{"id": 0x2B0, "data": "00112233445566778899", "period_ms": 20,
                                       "brs": True}])  # 10 bytes: needs FD regardless of the brs flag
    node.start()
    try:
        deadline = time.time() + 2
        seen = None
        while time.time() < deadline and seen is None:
            seen = next((f for f in trace.tail(100) if f["id"] == 0x2B0), None)
            time.sleep(0.02)
        assert seen is not None, "FdNode never appeared on the bus"
        assert seen["fd"] is True and seen["brs"] is True
        # CAN FD pads to the next valid DLC length (10 bytes -> 12), exactly as real hardware does.
        assert seen["data"] == "001122334455667788990000"
    finally:
        node.stop()
        registry.delete(node.id)


@requires_vcan
def test_node_esi_reflects_its_own_error_passive_state(client):
    """ESI announces the transmitting node's own ISO 11898-1 error state - it must flip to 1 once
    the node goes error-passive, and back to 0 after recovery, without anything else changing."""
    channels.get("vcan0").start()
    trace.frames.clear()
    node = registry.create("EsiNode", [{"id": 0x2C0, "data": "00112233445566778899", "period_ms": 20}])
    node.start()
    try:
        deadline = time.time() + 2
        while time.time() < deadline and not any(f["id"] == 0x2C0 for f in trace.tail(100)):
            time.sleep(0.02)
        active_frame = next(f for f in trace.tail(100) if f["id"] == 0x2C0)
        assert active_frame["esi"] is False

        client.post(f"/api/v1/can/nodes/{node.id}/errors", json={"action": "tx_error", "count": 16})
        assert node.errors.state == PASSIVE
        trace.frames.clear()
        deadline = time.time() + 2
        passive_frame = None
        while time.time() < deadline and passive_frame is None:
            passive_frame = next((f for f in trace.tail(100) if f["id"] == 0x2C0), None)
            time.sleep(0.02)
        assert passive_frame is not None and passive_frame["esi"] is True
    finally:
        node.stop()
        registry.delete(node.id)


def test_multi_signal_history_endpoint(client):
    signals.latest.clear()
    signals.history.clear()
    now = time.time()
    signals.history["RPM"] = __import__("collections").deque([(now, 1000.0), (now + 0.1, 1100.0)])
    signals.history["Temp"] = __import__("collections").deque([(now, 80.0)])
    r = client.get("/api/v1/can/signals/history?names=RPM,Temp&limit=10").get_json()
    assert [p["v"] for p in r["series"]["RPM"]] == [1000.0, 1100.0]
    assert len(r["series"]["Temp"]) == 1
    assert client.get("/api/v1/can/signals/history").status_code == 400
