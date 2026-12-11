"""Round 29: trace file replay — ASC/BLF/MF4 parsing + ReplaySession + REST API."""
import io
import time

import pytest

from opensdv.core.replay import _read_asc, _read_blf, _read_mf4, ReplayRegistry
from opensdv.core.trace import Trace


# ---- helpers ----------------------------------------------------------------

_SAMPLE_FRAMES = [
    {"time": 0.0, "channel": "vcan0", "id": 0x123, "data": "0102030405060708"},
    {"time": 0.02, "channel": "vcan0", "id": 0x456, "data": "aabbccdd00000000"},
    {"time": 0.04, "channel": "vcan0", "id": 0x789, "data": "deadbeef00000000"},
]

_ASC_TEXT = """\
date Thu Aug 23 19:37:35.000 2018
base hex  timestamps absolute
internal events logged
   0.000000 1  123  Rx   d 8 01 02 03 04 05 06 07 08
   0.020000 1  456  Rx   d 4 AA BB CC DD
   0.040000 1  789  Rx   d 4 DE AD BE EF
"""


class _FakeTrace:
    def __init__(self):
        self.received = []

    def add(self, can_id, data, **kw):
        self.received.append((can_id, bytes(data)))


# ---- 29.1 ASC parsing -------------------------------------------------------

def test_read_asc_basic():
    frames = _read_asc(_ASC_TEXT.encode())
    assert len(frames) == 3
    ts, can_id, data = frames[0]
    assert can_id == 0x123
    assert data == bytes([1, 2, 3, 4, 5, 6, 7, 8])
    assert abs(ts) < 1e-9


def test_read_asc_timestamps_preserved():
    frames = _read_asc(_ASC_TEXT.encode())
    assert abs(frames[1][0] - 0.02) < 1e-6
    assert abs(frames[2][0] - 0.04) < 1e-6


def test_read_asc_skips_header_lines():
    frames = _read_asc(_ASC_TEXT.encode())
    assert all(isinstance(f[1], int) for f in frames)


# ---- 29.2 BLF round-trip ----------------------------------------------------

def test_read_blf_round_trip():
    import tempfile, os
    from opensdv.core.blf import write_frames
    frames = _SAMPLE_FRAMES
    fd, path = tempfile.mkstemp(suffix=".blf")
    os.close(fd)
    try:
        write_frames(path, frames)
        with open(path, "rb") as f:
            data = f.read()
    finally:
        os.unlink(path)
    parsed = _read_blf(data)
    assert len(parsed) == 3
    ids = [f[1] for f in parsed]
    assert ids == [0x123, 0x456, 0x789]
    # timestamps are ordered and the gap between first two is ~20 ms
    assert parsed[2][0] > parsed[0][0]
    assert abs((parsed[1][0] - parsed[0][0]) - 0.02) < 0.005


# ---- 29.3 MF4 round-trip ----------------------------------------------------

def test_read_mf4_round_trip():
    import tempfile, os
    from opensdv.core.mf4 import write_frames
    frames = _SAMPLE_FRAMES
    fd, path = tempfile.mkstemp(suffix=".mf4")
    os.close(fd)
    try:
        write_frames(path, frames)
        with open(path, "rb") as f:
            data = f.read()
    finally:
        os.unlink(path)
    parsed = _read_mf4(data)
    assert len(parsed) == 3
    ids = [f[1] for f in parsed]
    assert ids == [0x123, 0x456, 0x789]
    assert parsed[0][2] == bytes([1, 2, 3, 4, 5, 6, 7, 8])


# ---- 29.4 ReplaySession via trace.add() -------------------------------------

def test_replay_session_injects_via_trace_add():
    fake = _FakeTrace()
    frames = [(0.0, 0x100, bytes([0xAA])), (0.0, 0x200, bytes([0xBB]))]
    from opensdv.core.replay import ReplaySession
    import uuid
    s = ReplaySession(uuid.uuid4().hex, frames, fake, speed=0.0)
    s.start()
    s._thread.join(timeout=3)
    assert s.status == "done"
    assert s.frames_sent == 2
    assert [r[0] for r in fake.received] == [0x100, 0x200]


def test_replay_session_cancel():
    fake = _FakeTrace()
    frames = [(i * 0.1, 0x100 + i, bytes([i])) for i in range(50)]
    from opensdv.core.replay import ReplaySession
    import uuid
    s = ReplaySession(uuid.uuid4().hex, frames, fake, speed=1.0)
    s.start()
    time.sleep(0.05)
    s.cancel()
    s._thread.join(timeout=2)
    assert s.status == "cancelled"
    assert s.frames_sent < 50


def test_replay_registry_create_and_get():
    fake = _FakeTrace()
    reg = ReplayRegistry()
    s = reg.create(_ASC_TEXT.encode(), "test.asc", fake, speed=0.0)
    s._thread.join(timeout=3)
    assert s.status == "done"
    assert reg.get(s.id) is s


def test_replay_registry_delete():
    fake = _FakeTrace()
    reg = ReplayRegistry()
    s = reg.create(_ASC_TEXT.encode(), "test.asc", fake, speed=0.0)
    s._thread.join(timeout=3)
    assert reg.delete(s.id) is True
    assert reg.get(s.id) is None


def test_replay_registry_unsupported_format():
    fake = _FakeTrace()
    reg = ReplayRegistry()
    with pytest.raises(ValueError, match="unsupported format"):
        reg.create(b"data", "trace.log", fake)


# ---- 29.5 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_list_replays_empty(client):
    r = client.get("/api/v1/can/replay")
    assert r.status_code == 200
    assert "replays" in r.get_json()


def test_start_replay_asc(client):
    data = io.BytesIO(_ASC_TEXT.encode())
    r = client.post("/api/v1/can/replay", data={"file": (data, "trace.asc"), "speed": "0"},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    body = r.get_json()
    assert body["total_frames"] == 3
    assert body["filename"] == "trace.asc"


def test_get_replay_by_id(client):
    data = io.BytesIO(_ASC_TEXT.encode())
    r = client.post("/api/v1/can/replay", data={"file": (data, "trace.asc"), "speed": "0"},
                    content_type="multipart/form-data")
    sid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/can/replay/{sid}")
    assert r2.status_code == 200
    assert r2.get_json()["id"] == sid


def test_get_replay_not_found(client):
    r = client.get("/api/v1/can/replay/doesnotexist")
    assert r.status_code == 404


def test_delete_replay(client):
    data = io.BytesIO(_ASC_TEXT.encode())
    r = client.post("/api/v1/can/replay", data={"file": (data, "trace.asc"), "speed": "0"},
                    content_type="multipart/form-data")
    sid = r.get_json()["id"]
    r2 = client.delete(f"/api/v1/can/replay/{sid}")
    assert r2.status_code == 200
    assert r2.get_json()["deleted"] == sid


def test_start_replay_missing_file(client):
    r = client.post("/api/v1/can/replay", data={"speed": "1"},
                    content_type="multipart/form-data")
    assert r.status_code == 400


def test_start_replay_bad_format(client):
    data = io.BytesIO(b"not a valid format")
    r = client.post("/api/v1/can/replay", data={"file": (data, "trace.log"), "speed": "1"},
                    content_type="multipart/form-data")
    assert r.status_code == 400
