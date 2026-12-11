"""Round 132: channel_stats WebSocket push on CAN frame arrival."""
import pytest
import time


def test_channel_stats_emitted_to_backlog():
    from opensdv.core import events
    from opensdv.runtime import channel_stats, _STATS_PUSH_INTERVAL, _stats_emit_times
    events.reset_backlog()

    # Force the last-emit time far in the past so the next frame triggers a push
    _stats_emit_times["vcan0"] = 0.0

    # Simulate a frame
    import opensdv.runtime as rt
    entry = {"channel": "vcan0", "id": 0x100, "data": "0102030405060708", "time": time.time()}
    rt._count(entry)

    bl = events.backlog(event="channel_stats")
    assert len(bl) >= 1, "channel_stats event not emitted after frame"
    payload = bl[-1]["data"]
    assert payload["channel"] == "vcan0"
    assert "total_frames" in payload
    assert "bus_load_percent" in payload


def test_channel_stats_push_throttled():
    """Two frames close together should produce only one push (throttled)."""
    import opensdv.runtime as rt
    from opensdv.core import events
    from opensdv.runtime import _stats_emit_times
    events.reset_backlog()

    _stats_emit_times["vcan1"] = 0.0  # first push allowed
    t = time.time()
    entry = {"channel": "vcan1", "id": 0x200, "data": "00" * 8, "time": t}
    rt._count(entry)
    # Immediately after — push should be throttled
    entry2 = {"channel": "vcan1", "id": 0x200, "data": "00" * 8, "time": t + 0.01}
    rt._count(entry2)

    bl = events.backlog(event="channel_stats")
    vcan1_entries = [e for e in bl if e["data"]["channel"] == "vcan1"]
    assert len(vcan1_entries) == 1, f"Expected 1 push, got {len(vcan1_entries)}"


def test_channel_stats_payload_has_messages():
    import opensdv.runtime as rt
    from opensdv.core import events
    from opensdv.runtime import _stats_emit_times
    events.reset_backlog()

    _stats_emit_times["vcan2"] = 0.0
    entry = {"channel": "vcan2", "id": 0x300, "data": "aabbccdd00000000", "time": time.time()}
    rt._count(entry)

    bl = events.backlog(event="channel_stats")
    vcan2 = [e for e in bl if e["data"]["channel"] == "vcan2"]
    assert vcan2, "No channel_stats for vcan2"
    payload = vcan2[-1]["data"]
    assert isinstance(payload.get("messages"), list)
