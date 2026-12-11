"""Round 64: per-channel frame-rate tracking — GET /can/channels/<name>/rate."""
import time
import pytest
from opensdv.core.channels import FrameRateTracker, ChannelRegistry


# ── 64.1 FrameRateTracker unit tests ─────────────────────────────────────────

def test_snapshot_zero_before_any_frames():
    tracker = FrameRateTracker(window=5.0)
    snap = tracker.snapshot()
    assert snap["fps_now"] == 0.0
    assert snap["fps_peak"] == 0.0
    assert snap["total_frames"] == 0


def test_snapshot_total_frames_increments():
    tracker = FrameRateTracker(window=5.0)
    tracker.on_frame()
    tracker.on_frame()
    assert tracker.snapshot()["total_frames"] == 2


def test_snapshot_fps_now_nonzero_after_frames():
    tracker = FrameRateTracker(window=5.0)
    for _ in range(10):
        tracker.on_frame()
    snap = tracker.snapshot()
    assert snap["fps_now"] > 0.0


def test_snapshot_fps_peak_gte_fps_now():
    tracker = FrameRateTracker(window=5.0)
    for _ in range(5):
        tracker.on_frame()
    snap = tracker.snapshot()
    assert snap["fps_peak"] >= snap["fps_now"]


def test_snapshot_window_s_matches():
    tracker = FrameRateTracker(window=3.0)
    snap = tracker.snapshot()
    assert snap["window_s"] == 3.0


# ── 64.2 ChannelRegistry.frame_rate unit tests ───────────────────────────────

def test_frame_rate_none_for_unknown_channel():
    registry = ChannelRegistry()
    assert registry.frame_rate("no_such_channel") is None


def test_frame_rate_nonzero_after_dispatch():
    registry = ChannelRegistry()
    entry = {"channel": "vcan_test", "id": 0x100, "data": "0000000000000000",
             "time": time.time()}
    registry.dispatch(entry)
    snap = registry.frame_rate("vcan_test")
    assert snap is not None
    assert snap["total_frames"] == 1


def test_frame_rate_accumulates():
    registry = ChannelRegistry()
    for _ in range(5):
        registry.dispatch({"channel": "vcan_acc", "id": 0x100,
                           "data": "0000000000000000", "time": time.time()})
    snap = registry.frame_rate("vcan_acc")
    assert snap["total_frames"] == 5


def test_dispatch_without_channel_does_not_create_tracker():
    registry = ChannelRegistry()
    registry.dispatch({"id": 0x100, "data": "0000000000000000", "time": time.time()})
    # no channel key — frame_rates should be empty
    assert registry._frame_rates == {}


# ── 64.3 REST endpoint ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_channel_rate_200(client):
    r = client.get("/api/v1/can/channels/vcan0/rate")
    assert r.status_code == 200


def test_channel_rate_zero_for_quiet_channel(client):
    r = client.get("/api/v1/can/channels/vcan0/rate")
    data = r.get_json()
    assert data["channel"] == "vcan0"
    assert "fps_now" in data
    assert "fps_peak" in data
    assert "total_frames" in data


def test_channel_rate_unknown_channel_returns_zeros(client):
    """Unknown channel returns 200 with zero fps (no CAN traffic, not an error)."""
    r = client.get("/api/v1/can/channels/fake_channel_xyz/rate")
    assert r.status_code == 200
    data = r.get_json()
    assert data["fps_now"] == 0.0
    assert data["total_frames"] == 0


def test_channel_rate_increments_after_dispatch(client):
    import opensdv.runtime as rt
    # Dispatch a synthetic frame on a named channel
    entry = {"channel": "rate_test_ch", "id": 0x200,
             "data": "0000000000000000", "time": time.time()}
    for _ in range(3):
        rt.channels.dispatch(entry)
    r = client.get("/api/v1/can/channels/rate_test_ch/rate")
    assert r.status_code == 200
    assert r.get_json()["total_frames"] >= 3
