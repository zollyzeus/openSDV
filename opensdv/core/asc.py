"""ASC (ASCII log format) writer for CAN frames.

Writes Vector-compatible ASC files via python-can's ASCWriter.
Frame dicts follow the same schema as blf.write_frames:
  {'time': float, 'channel': str, 'id': int, 'data': hex_str}

Usage::

    from opensdv.core.asc import write_frames
    write_frames("trace.asc", frames)
"""
from __future__ import annotations
from typing import List


def write_frames(path: str, frames: List[dict]) -> int:
    """Write CAN frames to an ASC file. Returns the number of frames written."""
    try:
        import can
    except ImportError:
        raise ImportError("python-can is required: pip install python-can") from None

    written = 0
    with can.ASCWriter(path) as writer:
        for f in frames:
            data = bytes.fromhex(f["data"]) if isinstance(f["data"], str) else bytes(f["data"])
            msg = can.Message(
                timestamp=f.get("time", 0.0),
                arbitration_id=f["id"],
                is_extended_id=bool(f["id"] & 0x80000000),
                data=data,
                is_fd=bool(f.get("fd", False)),
                bitrate_switch=bool(f.get("brs", False)),
                error_state_indicator=bool(f.get("esi", False)),
                is_error_frame=bool(f.get("error", False)),
            )
            writer(msg)
            written += 1
    return written
