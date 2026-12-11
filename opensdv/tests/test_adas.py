"""Tests for CANoe.ADAS scene replay (D2): AdasReplay unit tests and REST endpoints."""
import io
import os
import tempfile
import time

import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

try:
    import numpy as np
    from asammdf import MDF, Signal
    HAS_ASAMMDF = True
except ImportError:
    HAS_ASAMMDF = False

requires_asammdf = pytest.mark.skipif(not HAS_ASAMMDF, reason="asammdf not installed")


def _make_mf4(with_signals=False):
    """Create a minimal MF4 file with 2 CAN frames and optional sensor channels."""
    from asammdf.blocks.source_utils import Source
    from asammdf.blocks.v4_constants import BUS_TYPE_CAN, SOURCE_BUS

    t = np.array([0.0, 0.1], dtype="f8")
    source = Source(name="CAN", path="CAN", comment="", source_type=SOURCE_BUS, bus_type=BUS_TYPE_CAN)
    signals = [
        Signal(np.array([0x123, 0x456], dtype="u4"), t, name="CAN_DataFrame.ID", source=source),
        Signal(np.array([4, 2], dtype="u1"), t, name="CAN_DataFrame.DLC", source=source),
        Signal(np.array([[1,2,3,4]+[0]*60, [0xAB,0xCD]+[0]*62], dtype=np.uint8), t,
               name="CAN_DataFrame.DataBytes", source=source),
        Signal(np.array([0, 0], dtype="u1"), t, name="CAN_DataFrame.EDL", source=source),
        Signal(np.array([0, 0], dtype="u1"), t, name="CAN_DataFrame.BRS", source=source),
        Signal(np.array([0, 0], dtype="u1"), t, name="CAN_DataFrame.ESI", source=source),
        Signal(np.array([0, 0], dtype="u1"), t, name="CAN_DataFrame.BusChannel", source=source),
    ]
    if with_signals:
        signals.append(Signal(np.array([55.0, 60.0], dtype="f8"), t, name="GPS.Speed_kmh"))
        signals.append(Signal(np.array([48.0, 48.1], dtype="f8"), t, name="GPS.Latitude"))

    mdf = MDF(version="4.10")
    mdf.append(signals, comment="test", common_timebase=True)
    fd, path = tempfile.mkstemp(suffix=".mf4")
    os.close(fd)
    mdf.save(path, overwrite=True)
    with open(path, "rb") as f:
        data = f.read()
    os.unlink(path)
    return data


@requires_asammdf
def test_adas_replay_reads_can_frames():
    from opensdv.protocols.adas import AdasReplay
    data = _make_mf4()
    r = AdasReplay(data)
    assert len(r.can_frames) == 2
    ts0, cid0, raw0 = r.can_frames[0]
    assert cid0 == 0x123
    assert raw0 == bytes([1, 2, 3, 4])


@requires_asammdf
def test_adas_replay_reads_signal_channels():
    from opensdv.protocols.adas import AdasReplay
    data = _make_mf4(with_signals=True)
    r = AdasReplay(data)
    names = {ch.name for ch in r.signal_channels}
    assert "GPS.Speed_kmh" in names
    assert "GPS.Latitude" in names
    # CAN channels should NOT appear
    assert not any(ch.name.startswith("CAN_DataFrame.") for ch in r.signal_channels)


@requires_asammdf
def test_adas_replay_no_signal_channels_when_absent():
    from opensdv.protocols.adas import AdasReplay
    data = _make_mf4(with_signals=False)
    r = AdasReplay(data)
    # Only CAN channels present — signal_channels should be empty
    assert len(r.signal_channels) == 0


@requires_asammdf
def test_adas_replay_signals_ordered_by_time():
    from opensdv.protocols.adas import AdasReplay
    data = _make_mf4(with_signals=True)
    r = AdasReplay(data)
    events = list(r.replay_signals())
    for i in range(len(events) - 1):
        assert events[i][0] <= events[i+1][0]


@requires_asammdf
def test_adas_replay_summary():
    from opensdv.protocols.adas import AdasReplay
    data = _make_mf4(with_signals=True)
    r = AdasReplay(data)
    s = r.summary()
    assert s["can_frames"] == 2
    assert s["signal_channels"] == 2
    assert s["duration_s"] == pytest.approx(0.1, abs=0.01)


@requires_asammdf
def test_adas_replay_session_runs_to_done():
    from opensdv.protocols.adas import AdasReplay, AdasReplaySession
    import uuid

    class _FakeTrace:
        def __init__(self): self.added = []
        def add(self, can_id, data): self.added.append(can_id)

    data = _make_mf4()
    adas = AdasReplay(data)
    tr = _FakeTrace()
    session = AdasReplaySession(uuid.uuid4().hex, adas, tr, speed=100.0)
    session.start()
    # Wait for completion (speed=100x, 0.1s file duration → 0.001s real time)
    deadline = time.time() + 2.0
    while session.status == "running" and time.time() < deadline:
        time.sleep(0.05)
    assert session.status == "done"
    assert session.can_frames_sent == 2
    assert set(tr.added) == {0x123, 0x456}


@requires_asammdf
def test_adas_replay_session_sysvar_fn_called():
    from opensdv.protocols.adas import AdasReplay, AdasReplaySession
    import uuid

    class _FakeTrace:
        def add(self, *a): pass

    data = _make_mf4(with_signals=True)
    adas = AdasReplay(data)
    calls = {}
    def sysvar_fn(name, val):
        calls[name] = val

    session = AdasReplaySession(uuid.uuid4().hex, adas, _FakeTrace(),
                                sysvar_fn=sysvar_fn, speed=100.0)
    session.start()
    deadline = time.time() + 2.0
    while session.status == "running" and time.time() < deadline:
        time.sleep(0.05)
    assert session.status == "done"
    assert "GPS.Speed_kmh" in calls


# ---- REST endpoint tests ----------------------------------------------------

@pytest.fixture(scope="module")
def client():
    from opensdv.web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_list_adas_replays_initially_empty(client):
    r = client.get("/api/v1/can/adas-replay")
    assert r.status_code == 200
    assert isinstance(r.get_json()["replays"], list)


def test_adas_replay_missing_file_returns_400(client):
    r = client.post("/api/v1/can/adas-replay")
    assert r.status_code == 400


@requires_asammdf
def test_adas_replay_upload_mf4(client):
    data = _make_mf4(with_signals=True)
    r = client.post("/api/v1/can/adas-replay",
                    data={"file": (io.BytesIO(data), "scene.mf4"), "speed": "100"},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    body = r.get_json()
    assert body["can_frames"] == 2
    assert "id" in body
    sid = body["id"]
    r2 = client.get(f"/api/v1/can/adas-replay/{sid}")
    assert r2.status_code == 200
