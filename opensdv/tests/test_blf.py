"""BLF export: the file is read back by python-can's independent BLF reader with the same frames."""
import os
import tempfile

import can

from opensdv.core.blf import write_frames


def test_blf_roundtrip_with_python_can():
    frames = [{"time": 1000.0 + i * 0.01, "channel": "vcan0",
               "id": 0x123 if i % 2 == 0 else 0x18FEF100, "data": f"{i:02x}0102030405060708"[:16]}
              for i in range(3000)]
    path = os.path.join(tempfile.mkdtemp(), "trace.blf")
    info = write_frames(path, frames)
    assert info["objects"] == 3000
    msgs = list(can.io.BLFReader(path))
    assert len(msgs) == 3000
    assert msgs[0].arbitration_id == 0x123 and not msgs[0].is_extended_id
    assert msgs[1].arbitration_id == 0x18FEF100 and msgs[1].is_extended_id
    assert msgs[5].data.hex() == frames[5]["data"]
    assert abs((msgs[-1].timestamp - msgs[0].timestamp) - 29.99) < 0.01
