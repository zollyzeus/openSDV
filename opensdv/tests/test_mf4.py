"""MF4 export: the file is read back by asammdf's own channel access with the same frames,
including CAN FD (DataLength > 8, EDL set) which the BLF writer cannot carry at all."""
import os
import tempfile

import pytest

try:
    from asammdf import MDF
    HAS_ASAMMDF = True
except ImportError:
    HAS_ASAMMDF = False

from opensdv.core.mf4 import write_frames

requires_asammdf = pytest.mark.skipif(not HAS_ASAMMDF, reason="asammdf not installed (pip3 install asammdf)")


@requires_asammdf
def test_mf4_roundtrip_classic_and_fd_frames():
    fd_data = "aabbccddeeff00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff0011"  # 40 bytes
    frames = [
        {"time": 1000.0, "channel": "vcan0", "id": 0x123, "data": "0102030405060708", "fd": False},
        {"time": 1000.01, "channel": "vcan0", "id": 0x456, "data": fd_data, "fd": True,
         "brs": True, "esi": True},
        {"time": 1000.02, "channel": "vcan1", "id": 0x789, "data": "aa", "fd": False},
    ]
    path = os.path.join(tempfile.mkdtemp(), "trace.mf4")
    info = write_frames(path, frames)
    assert info["frames"] == 3
    assert info["channels"] == {"vcan0": 0, "vcan1": 1}

    mdf = MDF(path)
    ids = list(mdf.get("CAN_DataFrame.ID").samples)
    dlc = list(mdf.get("CAN_DataFrame.DLC").samples)
    edl = list(mdf.get("CAN_DataFrame.EDL").samples)
    brs = list(mdf.get("CAN_DataFrame.BRS").samples)
    esi = list(mdf.get("CAN_DataFrame.ESI").samples)
    bus = list(mdf.get("CAN_DataFrame.BusChannel").samples)
    data = mdf.get("CAN_DataFrame.DataBytes").samples

    assert ids == [0x123, 0x456, 0x789]
    assert dlc == [8, 40, 1]
    assert edl == [0, 1, 0]  # only the second frame is CAN FD
    assert brs == [0, 1, 0]  # only the FD frame has bit rate switch set
    assert esi == [0, 1, 0]  # only the FD frame has the error-state indicator set
    assert bus == [0, 0, 1]  # vcan0 then vcan1, numbered in first-seen order

    assert bytes(data[0][:8]).hex() == "0102030405060708"
    assert bytes(data[1][:40]).hex() == fd_data
    assert all(b == 0 for b in data[1][40:])  # padding past the real length is zero
    assert bytes(data[2][:1]).hex() == "aa"


@requires_asammdf
def test_mf4_empty_trace_writes_a_valid_file():
    path = os.path.join(tempfile.mkdtemp(), "empty.mf4")
    info = write_frames(path, [])
    assert info["frames"] == 0
    mdf = MDF(path)  # must open without error
    mdf.close()


@requires_asammdf
def test_mf4_export_via_rest_api(tmp_path):
    import io
    from opensdv.runtime import channels, trace

    trace.add(0x321, bytes.fromhex("deadbeef"))
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.get("/api/v1/can/export.mf4")
    assert r.status_code == 200
    assert r.content_type == "application/octet-stream"

    path = tmp_path / "from_rest.mf4"
    path.write_bytes(r.data)
    mdf = MDF(str(path))
    ids = list(mdf.get("CAN_DataFrame.ID").samples)
    assert 0x321 in ids


def test_mf4_export_unknown_channel_returns_404():
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.get("/api/v1/can/export.mf4?channel=does-not-exist")
    assert r.status_code == 404
