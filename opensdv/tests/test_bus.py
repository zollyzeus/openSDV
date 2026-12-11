"""Acceptance (Phase 2): two virtual nodes exchange periodic frames on the real vcan0 bus,
and the trace captures them. Skipped when vcan0 is not present."""
import os
import time

import pytest

from opensdv.core import can_io
from opensdv.core.nodes import NodeRegistry
from opensdv.core.trace import Trace

CHANNEL = "vcan0"
requires_vcan = pytest.mark.skipif(not os.path.isdir(f"/sys/class/net/{CHANNEL}"),
                                   reason="vcan0 not present")


def test_frame_roundtrip_codec():
    can_id, data = can_io.decode(can_io.encode(0x123, b"\x10\x20"))
    assert can_id == 0x123 and data == b"\x10\x20"


@requires_vcan
def test_two_nodes_exchange_frames_on_vcan0():
    trace = Trace(CHANNEL)
    reg = NodeRegistry(CHANNEL)
    engine = reg.create("Engine_ECU", [{"id": 0x123, "period_ms": 20, "data": "1020304050607080"}])
    brake = reg.create("Brake_ECU", [{"id": 0x456, "period_ms": 20, "data": "0102"}])
    trace.start()
    try:
        reg.start_all()
        time.sleep(1.0)
        reg.stop_all()
        time.sleep(0.3)
        ids = {f["id"] for f in trace.tail(10000)}
    finally:
        reg.stop_all()
        trace.stop()
    assert 0x123 in ids and 0x456 in ids
    assert engine.sent > 10 and brake.sent > 10
