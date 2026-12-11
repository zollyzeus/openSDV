"""Sprint 8b — Graphics window: StripChart rolling buffer and SSE feed."""
import sys
import time

import pytest

REPO_ROOT = __import__("pathlib").Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))


# ---------------------------------------------------------------------------
# StripChart unit tests
# ---------------------------------------------------------------------------

def test_stripchart_importable():
    from opensdv.core.stripchart import StripChart
    assert StripChart is not None


def test_stripchart_push_and_view():
    from opensdv.core.stripchart import StripChart
    chart = StripChart(window_s=10.0)
    chart.push("VehicleSpeed", 1.0, 80.0)
    chart.push("VehicleSpeed", 1.5, 85.0)
    chart.push("VehicleSpeed", 2.0, 90.0)
    v = chart.view("VehicleSpeed")
    assert v["current"] == 90.0
    assert v["min"] == 80.0
    assert v["max"] == 90.0
    assert len(v["values"]) == 3


def test_stripchart_window_eviction():
    from opensdv.core.stripchart import StripChart
    chart = StripChart(window_s=1.0)
    # Push old samples (> 1 s behind) and one recent sample
    chart.push("VehicleSpeed", 0.0, 10.0)
    chart.push("VehicleSpeed", 0.5, 20.0)
    chart.push("VehicleSpeed", 10.0, 80.0)  # t=10 → cutoff is 9.0 → first two evicted
    v = chart.view("VehicleSpeed")
    assert v["count"] == 1
    assert v["current"] == 80.0


def test_stripchart_empty_signal_returns_nones():
    from opensdv.core.stripchart import StripChart
    chart = StripChart()
    v = chart.view("NonExistent")
    assert v["current"] is None
    assert v["values"] == []


def test_stripchart_multi_signal():
    from opensdv.core.stripchart import StripChart
    chart = StripChart(window_s=10.0)
    t = time.time()
    chart.push_dict(t, {"VehicleSpeed": 80.0, "CC_SetSpeed": 80.0, "ActualSpeed": 79.5})
    sigs = chart.signals()
    assert "VehicleSpeed" in sigs
    assert "CC_SetSpeed" in sigs
    assert "ActualSpeed" in sigs


def test_stripchart_snapshot():
    from opensdv.core.stripchart import StripChart
    chart = StripChart()
    t = time.time()
    chart.push("VehicleSpeed", t, 80.0)
    chart.push("CC_Active", t, 1.0)
    snap = chart.snapshot()
    assert snap["VehicleSpeed"] == 80.0
    assert snap["CC_Active"] == 1.0


def test_stripchart_since_filter():
    from opensdv.core.stripchart import StripChart
    chart = StripChart(window_s=60.0)
    chart.push("VehicleSpeed", 1.0, 10.0)
    chart.push("VehicleSpeed", 2.0, 20.0)
    chart.push("VehicleSpeed", 3.0, 30.0)
    v = chart.view("VehicleSpeed", since=2.0)
    assert v["count"] == 2  # t=2.0 and t=3.0


def test_stripchart_max_per_signal_cap():
    from opensdv.core.stripchart import StripChart
    chart = StripChart(window_s=9999.0, max_per_signal=10)
    for i in range(20):
        chart.push("rpm", float(i), float(i * 100))
    v = chart.view("rpm")
    assert v["count"] == 10


def test_stripchart_global_instance():
    from opensdv.core.stripchart import _chart
    assert _chart is not None
    _chart.push("test_signal", time.time(), 42.0)
    v = _chart.view("test_signal")
    assert v["current"] == 42.0


# ---------------------------------------------------------------------------
# SSE stream generator
# ---------------------------------------------------------------------------

def test_stripchart_sse_stream_yields_bytes():
    from opensdv.core.stripchart import StripChart
    chart = StripChart()
    chart.push("VehicleSpeed", time.time(), 80.0)
    gen = chart.sse_stream("VehicleSpeed", poll_ms=1.0)
    chunk = next(gen)
    assert chunk.startswith(b"data: ")
    assert b"\n\n" in chunk


def test_stripchart_sse_all_signals():
    from opensdv.core.stripchart import StripChart
    import json
    chart = StripChart()
    chart.push("VehicleSpeed", time.time(), 80.0)
    chart.push("ActualSpeed", time.time(), 79.5)
    gen = chart.sse_stream(poll_ms=1.0)
    chunk = next(gen)
    assert chunk.startswith(b"data: ")
    payload = json.loads(chunk[6:].strip())
    assert "signals" in payload
    assert "VehicleSpeed" in payload["signals"]


# ---------------------------------------------------------------------------
# CC-specific integration: feed CAN signals into StripChart
# ---------------------------------------------------------------------------

def test_stripchart_cc_scenario():
    """Simulate CC activation: VehicleSpeed rises then CC_SetSpeed latches."""
    from opensdv.core.stripchart import StripChart
    chart = StripChart(window_s=30.0)
    t0 = time.time()
    for i, speed in enumerate([0, 20, 40, 60, 80]):
        chart.push("VehicleSpeed", t0 + i * 0.1, float(speed))
    chart.push("CC_Active", t0 + 0.5, 0.0)
    chart.push("CC_Active", t0 + 0.5, 1.0)
    chart.push("CC_SetSpeed", t0 + 0.5, 80.0)

    v_speed = chart.view("VehicleSpeed")
    v_cc = chart.view("CC_Active")
    v_set = chart.view("CC_SetSpeed")

    assert v_speed["current"] == 80.0
    assert v_cc["current"] == 1.0
    assert v_set["current"] == 80.0
