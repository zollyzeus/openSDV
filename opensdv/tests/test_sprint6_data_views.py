"""Sprint 6: Data and views — BLF CAN FD, state tracker, pre-trigger, measurement API."""
import os
import tempfile
import pytest


# ---------------------------------------------------------------------------
# BLF — classic CAN (regression)
# ---------------------------------------------------------------------------

CLASSIC_FRAMES = [
    {"time": 1700000000.0, "channel": "vcan0", "id": 0x100, "data": "DEADBEEF01020304"},
    {"time": 1700000000.1, "channel": "vcan0", "id": 0x200, "data": "0102030405060708"},
]


def _write_blf(frames):
    from opensdv.core.blf import write_frames
    with tempfile.NamedTemporaryFile(suffix=".blf", delete=False) as fh:
        path = fh.name
    write_frames(path, frames)
    return path


def test_blf_classic_write():
    path = _write_blf(CLASSIC_FRAMES)
    try:
        assert os.path.exists(path)
        assert os.path.getsize(path) > 144
    finally:
        os.unlink(path)


def test_blf_classic_readback():
    pytest.importorskip("can")
    import can
    path = _write_blf(CLASSIC_FRAMES)
    try:
        frames = list(can.BLFReader(path))
        assert len(frames) == 2
        assert frames[0].arbitration_id == 0x100
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# BLF — CAN FD frames
# ---------------------------------------------------------------------------

FD_FRAMES = [
    {"time": 1700000000.0, "channel": "vcan0", "id": 0x300, "data": "AA" * 12, "fd": True, "brs": True},
    {"time": 1700000000.1, "channel": "vcan0", "id": 0x400, "data": "BB" * 64, "fd": True, "brs": True, "esi": False},
]


def test_blf_fd_write():
    path = _write_blf(FD_FRAMES)
    try:
        assert os.path.getsize(path) > 144
    finally:
        os.unlink(path)


def test_blf_fd_object_type():
    """Verify that FD frames produce a larger file than classic frames of same count."""
    classic_path = _write_blf(CLASSIC_FRAMES)
    fd_path = _write_blf(FD_FRAMES)
    try:
        classic_size = os.path.getsize(classic_path)
        fd_size = os.path.getsize(fd_path)
        # FD frames have 64-byte data fields; file should be larger than classic
        assert fd_size > classic_size
    finally:
        os.unlink(classic_path)
        os.unlink(fd_path)


# ---------------------------------------------------------------------------
# BLF — error frames
# ---------------------------------------------------------------------------

ERROR_FRAMES = [
    {"time": 1700000000.0, "channel": "vcan0", "id": 0, "data": "04", "error": True, "error_flags": 0x0020},
]


def test_blf_error_write():
    path = _write_blf(ERROR_FRAMES)
    try:
        assert os.path.getsize(path) > 144
    finally:
        os.unlink(path)


def test_blf_mixed_frame_types():
    frames = CLASSIC_FRAMES + FD_FRAMES + ERROR_FRAMES
    from opensdv.core.blf import write_frames
    with tempfile.NamedTemporaryFile(suffix=".blf", delete=False) as fh:
        path = fh.name
    try:
        result = write_frames(path, frames)
        assert result["objects"] == len(frames)
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# MF4 bus logging (regression + CAN FD)
# ---------------------------------------------------------------------------

MF4_FRAMES = [
    {"time": 0.001, "channel": "vcan0", "id": 0x100, "data": "AABBCCDD", "fd": False},
    {"time": 0.002, "channel": "vcan0", "id": 0x200, "data": "11223344", "fd": False},
]

MF4_FD_FRAMES = [
    {"time": 0.001, "channel": "vcan0", "id": 0x100, "data": "AA" * 8, "fd": False},
    {"time": 0.002, "channel": "vcan0", "id": 0x200, "data": "BB" * 12, "fd": True, "brs": True},
]


def test_mf4_write_classic():
    pytest.importorskip("asammdf")
    from opensdv.core.mf4 import write_frames
    with tempfile.NamedTemporaryFile(suffix=".mf4", delete=False) as fh:
        path = fh.name
    try:
        result = write_frames(path, MF4_FRAMES)
        assert os.path.getsize(path) > 0
    finally:
        os.unlink(path)


def test_mf4_write_fd():
    pytest.importorskip("asammdf")
    from opensdv.core.mf4 import write_frames
    with tempfile.NamedTemporaryFile(suffix=".mf4", delete=False) as fh:
        path = fh.name
    try:
        result = write_frames(path, MF4_FD_FRAMES)
        assert os.path.getsize(path) > 0
    finally:
        os.unlink(path)


def test_mf4_readback():
    pytest.importorskip("asammdf")
    from opensdv.core.mf4 import write_frames
    from asammdf import MDF
    with tempfile.NamedTemporaryFile(suffix=".mf4", delete=False) as fh:
        path = fh.name
    try:
        write_frames(path, MF4_FRAMES)
        mdf = MDF(path)
        # Check at least one channel was written
        channels = list(mdf.channels_db.keys())
        assert len(channels) > 0
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# StateTracker
# ---------------------------------------------------------------------------

def test_state_tracker_basic():
    from opensdv.core.state_tracker import StateTracker
    t = StateTracker()
    t.update("RPM", 1000.0, timestamp=0.0)
    t.update("RPM", 1500.0, timestamp=0.1)
    assert t.get("RPM") == pytest.approx(1500.0)
    assert t.timestamp("RPM") == pytest.approx(0.1)


def test_state_tracker_history():
    from opensdv.core.state_tracker import StateTracker
    t = StateTracker()
    for i in range(5):
        t.update("SPD", float(i * 10), timestamp=float(i))
    history = t.history("SPD")
    assert len(history) == 5
    assert history[-1] == (4.0, 40.0)


def test_state_tracker_transitions():
    from opensdv.core.state_tracker import StateTracker
    t = StateTracker()
    t.update("Gear", 1.0, timestamp=0.0)
    t.update("Gear", 2.0, timestamp=1.0)
    t.update("Gear", 3.0, timestamp=2.0)
    trans = t.transitions("Gear")
    assert len(trans) == 2
    assert trans[0][2] == 1.0  # old value
    assert trans[0][3] == 2.0  # new value


def test_state_tracker_threshold():
    from opensdv.core.state_tracker import StateTracker
    t = StateTracker(threshold=50.0)  # only record changes > 50
    t.update("RPM", 1000.0, timestamp=0.0)
    t.update("RPM", 1030.0, timestamp=0.1)  # change < 50, no transition
    t.update("RPM", 1100.0, timestamp=0.2)  # change > 50 from 1000, transition
    trans = t.transitions("RPM")
    # First transition: 1000→1030 (diff=30 < 50, no transition)
    # Second transition: 1030→1100 (diff=70 > 50, transition)
    assert len(trans) == 1
    assert trans[0][3] == pytest.approx(1100.0)


def test_state_tracker_snapshot():
    from opensdv.core.state_tracker import StateTracker
    t = StateTracker()
    t.update("A", 1.0)
    t.update("B", 2.0)
    snap = t.snapshot()
    assert snap == {"A": 1.0, "B": 2.0}


def test_state_tracker_clear():
    from opensdv.core.state_tracker import StateTracker
    t = StateTracker()
    t.update("X", 42.0)
    t.clear("X")
    assert t.get("X") is None
    t.update("Y", 1.0)
    t.clear()
    assert t.names() == []


def test_state_tracker_bulk_update():
    from opensdv.core.state_tracker import StateTracker
    t = StateTracker()
    t.update_from_dict({"RPM": 1200.0, "SPD": 60.0}, timestamp=0.5)
    assert t.get("RPM") == pytest.approx(1200.0)
    assert t.get("SPD") == pytest.approx(60.0)


# ---------------------------------------------------------------------------
# PreTriggerBuffer
# ---------------------------------------------------------------------------

def _make_frame(t, fid=0x100):
    return {"time": t, "id": fid, "data": "aabb"}


def test_pretrigger_push_and_contents():
    from opensdv.core.pretrigger import PreTriggerBuffer
    buf = PreTriggerBuffer(window_ms=200)
    for i in range(5):
        buf.push(_make_frame(float(i) * 0.05))
    assert len(buf) == 5


def test_pretrigger_time_eviction():
    from opensdv.core.pretrigger import PreTriggerBuffer
    buf = PreTriggerBuffer(window_ms=100)  # keep 100 ms
    # Push frames from t=0 to t=0.5
    for i in range(11):
        buf.push(_make_frame(float(i) * 0.05))
    # Latest t=0.5; window=0.1 → should keep only t >= 0.4
    contents = buf.contents()
    times = [f["time"] for f in contents]
    assert min(times) >= 0.4 - 1e-9


def test_pretrigger_max_frames():
    from opensdv.core.pretrigger import PreTriggerBuffer
    buf = PreTriggerBuffer(max_frames=3)
    for i in range(10):
        buf.push(_make_frame(float(i)))
    assert len(buf) == 3


def test_pretrigger_freeze():
    from opensdv.core.pretrigger import PreTriggerBuffer
    buf = PreTriggerBuffer(window_ms=500)
    for i in range(5):
        buf.push(_make_frame(float(i) * 0.1))
    pre = buf.freeze(trigger_time=0.3)
    times = [f["time"] for f in pre]
    assert max(times) <= 0.3 + 1e-9


def test_pretrigger_auto_trigger():
    from opensdv.core.pretrigger import PreTriggerBuffer
    buf = PreTriggerBuffer(window_ms=500)
    buf.set_trigger(lambda f: f["id"] == 0x200)
    buf.push(_make_frame(0.1, fid=0x100))
    buf.push(_make_frame(0.2, fid=0x100))
    triggered = buf.push(_make_frame(0.3, fid=0x200))  # trigger fires here
    assert triggered is True
    assert buf.is_triggered()
    frozen = buf.frozen()
    assert frozen is not None
    assert any(f["id"] == 0x200 for f in frozen)


def test_pretrigger_clear():
    from opensdv.core.pretrigger import PreTriggerBuffer
    buf = PreTriggerBuffer(window_ms=100)
    buf.push(_make_frame(1.0))
    buf.freeze()
    buf.clear()
    assert len(buf) == 0
    assert not buf.is_triggered()


# ---------------------------------------------------------------------------
# MeasurementApi
# ---------------------------------------------------------------------------

def test_measurement_start_stop():
    from opensdv.scripting.measurement_api import MeasurementApi
    m = MeasurementApi()
    assert m.state() == "stopped"
    m.start()
    assert m.state() == "running"
    m.stop()
    assert m.state() == "stopped"


def test_measurement_duration():
    import time
    from opensdv.scripting.measurement_api import MeasurementApi
    m = MeasurementApi()
    m.start()
    time.sleep(0.05)
    m.stop()
    assert m.duration() >= 0.04


def test_measurement_already_running():
    from opensdv.scripting.measurement_api import MeasurementApi
    m = MeasurementApi()
    m.start()
    result = m.start()
    assert result == "already_running"
    m.stop()


def test_measurement_frame_collection():
    from opensdv.scripting.measurement_api import MeasurementApi
    m = MeasurementApi()
    m.start()
    for i in range(5):
        m.push_frame({"time": float(i), "id": 0x100, "data": "aabb"})
    m.stop()
    frames = m.get_frames()
    assert len(frames) == 5


def test_measurement_trigger():
    from opensdv.scripting.measurement_api import MeasurementApi
    m = MeasurementApi()
    events = []
    m.add_listener(events.append)
    m.start()
    m.set_trigger(lambda f: f.get("id") == 0x200)
    m.check_trigger({"id": 0x100})  # no trigger
    m.check_trigger({"id": 0x200})  # trigger fires
    assert "trigger" in events
    assert m.state() == "triggered"


def test_measurement_listener_start_stop():
    from opensdv.scripting.measurement_api import MeasurementApi
    m = MeasurementApi()
    events = []
    m.add_listener(events.append)
    m.start()
    m.stop()
    assert events == ["start", "stop"]


def test_measurement_free_functions():
    from opensdv.scripting import measurement_api as mapi
    mapi._mapi.reset()
    result = mapi.measurementStart()
    assert result == "ok"
    assert mapi.getMeasurementState() == "running"
    mapi.measurementStop()
    assert mapi.getMeasurementState() == "stopped"
    assert mapi.getMeasurementDuration() >= 0.0


# ---------------------------------------------------------------------------
# CAPL startMeasurement / stopMeasurement builtins
# ---------------------------------------------------------------------------

def test_capl_start_stop_measurement_translates():
    from opensdv.scripting.capl import translate
    src = """
variables { }
on start {
  startMeasurement();
  stopMeasurement();
}
"""
    out = translate(src)
    assert "_rt.start_measurement()" in out
    assert "_rt.stop_measurement()" in out


def test_capl_start_measurement_runtime():
    """startMeasurement() / stopMeasurement() affect MeasurementApi._mapi."""
    from opensdv.scripting import measurement_api as mapi
    from opensdv.scripting import capl_runtime as _rt
    mapi._mapi.reset()
    _rt.start_measurement()
    assert mapi._mapi.state() == "running"
    _rt.stop_measurement()
    assert mapi._mapi.state() == "stopped"


# ---------------------------------------------------------------------------
# Seeded-fault log generator
# ---------------------------------------------------------------------------

_BASE_FRAMES = [
    {"time": 0.001, "channel": "vcan0", "id": 0x100, "data": "AABB"},
    {"time": 0.002, "channel": "vcan0", "id": 0x200, "data": "CCDD"},
    {"time": 0.003, "channel": "vcan0", "id": 0x300, "data": "EEFF"},
]


def test_fault_inject_error_frame():
    from opensdv.core.fault_log import inject_faults
    result = inject_faults(_BASE_FRAMES, [{"type": "error_frame", "after_index": 0, "ecc": 4}])
    assert len(result) == 4
    err = [f for f in result if f.get("error")]
    assert len(err) == 1
    assert err[0]["data"] == "04"


def test_fault_inject_corrupt_data():
    from opensdv.core.fault_log import inject_faults
    result = inject_faults(_BASE_FRAMES, [{"type": "corrupt_data", "index": 1, "byte": 0, "value": "FF"}])
    assert len(result) == 3
    assert result[1]["data"].upper().startswith("FF")


def test_fault_inject_drop():
    from opensdv.core.fault_log import inject_faults
    result = inject_faults(_BASE_FRAMES, [{"type": "drop", "index": 1}])
    assert len(result) == 2
    ids = [f["id"] for f in result]
    assert 0x200 not in ids


def test_fault_inject_duplicate():
    from opensdv.core.fault_log import inject_faults
    result = inject_faults(_BASE_FRAMES, [{"type": "duplicate", "index": 0}])
    assert len(result) == 4
    assert sum(1 for f in result if f["id"] == 0x100) == 2


def test_fault_inject_delay():
    from opensdv.core.fault_log import inject_faults
    result = inject_faults(_BASE_FRAMES, [{"type": "delay", "index": 2, "delta_ms": 100}])
    assert len(result) == 3
    # frame at index 2 should now be ~0.1s later
    assert result[2]["time"] >= 0.003 + 0.099


def test_fault_inject_no_mutation_of_input():
    from opensdv.core.fault_log import inject_faults
    orig = [dict(f) for f in _BASE_FRAMES]
    inject_faults(_BASE_FRAMES, [{"type": "corrupt_data", "index": 0, "byte": 0, "value": "00"}])
    assert _BASE_FRAMES[0]["data"] == orig[0]["data"]
