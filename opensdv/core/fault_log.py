"""Seeded-fault log generator: inject known error events into a CAN frame stream.

Produces a list of frame dicts (compatible with blf.write_frames / asc.write_frames) where
error frames, bus-off events, or corrupted frames are inserted at specified positions.

Usage::

    from opensdv.core.fault_log import inject_faults

    frames = [
        {"time": 0.001, "channel": "vcan0", "id": 0x100, "data": "aabb"},
        {"time": 0.002, "channel": "vcan0", "id": 0x200, "data": "ccdd"},
    ]
    result = inject_faults(frames, [
        {"type": "error_frame", "after_index": 0, "ecc": 0x04, "flags": 0},
        {"type": "corrupt_data", "index": 1, "byte": 0, "value": "FF"},
    ])

Fault types
-----------
error_frame     Insert a CAN error frame (error=True) after frame at `after_index`.
                Optional: ecc (int, default 0), flags (int, default 0).
corrupt_data    Replace a data byte in the frame at `index`.
                Required: byte (byte index), value (hex str or int).
drop            Drop the frame at `index` entirely (removes it from output).
duplicate       Duplicate the frame at `index`, inserting a copy immediately after.
delay           Shift the timestamp of frame at `index` by `delta_ms` milliseconds.
"""
from __future__ import annotations
from typing import Any, Dict, List


def inject_faults(frames: List[Dict[str, Any]],
                  faults: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return a new frame list with the specified faults injected.

    Frames are deep-copied; the input list is not modified.
    Faults are applied in the order given; index references always refer to the
    *original* frame at that position (before any earlier fault shifts indices).
    """
    # Work on a mutable list of (original_index, frame_copy) so index refs stay stable
    result: List[Dict[str, Any]] = [dict(f) for f in frames]

    # Build a set of indices to drop, and collect insertions / mutations
    drops: set = set()
    insertions: List[tuple] = []  # (after_original_index, frame_dict)
    # mutations applied directly to result list copies

    for fault in faults:
        ftype = fault.get("type", "error_frame")

        if ftype == "error_frame":
            after = int(fault.get("after_index", 0))
            if after >= len(result):
                continue
            ref = result[after]
            ts = ref["time"] + 1e-6  # 1 µs after the reference frame
            ecc = int(fault.get("ecc", 0))
            flags = int(fault.get("flags", 0))
            err_frame = {
                "time": ts,
                "channel": ref.get("channel", "vcan0"),
                "id": 0,
                "data": f"{ecc:02X}",
                "error": True,
                "error_flags": flags,
            }
            insertions.append((after, err_frame))

        elif ftype == "corrupt_data":
            idx = int(fault.get("index", 0))
            if idx >= len(result):
                continue
            byte_pos = int(fault.get("byte", 0))
            raw_val = fault.get("value", "00")
            if isinstance(raw_val, int):
                byte_val = raw_val & 0xFF
            else:
                byte_val = int(str(raw_val), 16) & 0xFF
            data_hex = result[idx].get("data", "")
            data_bytes = bytearray.fromhex(data_hex.ljust(2, "0") if data_hex else "00")
            if byte_pos < len(data_bytes):
                data_bytes[byte_pos] = byte_val
            else:
                while len(data_bytes) <= byte_pos:
                    data_bytes.append(0)
                data_bytes[byte_pos] = byte_val
            result[idx] = dict(result[idx])
            result[idx]["data"] = data_bytes.hex().upper()

        elif ftype == "drop":
            idx = int(fault.get("index", 0))
            if idx < len(result):
                drops.add(idx)

        elif ftype == "duplicate":
            idx = int(fault.get("index", 0))
            if idx >= len(result):
                continue
            copy = dict(result[idx])
            copy["time"] = result[idx]["time"] + 1e-7
            insertions.append((idx, copy))

        elif ftype == "delay":
            idx = int(fault.get("index", 0))
            if idx >= len(result):
                continue
            delta_s = float(fault.get("delta_ms", 0)) / 1000.0
            result[idx] = dict(result[idx])
            result[idx]["time"] = result[idx]["time"] + delta_s

    # Apply drops
    result = [f for i, f in enumerate(result) if i not in drops]

    # Apply insertions (after_original_index adjusted for already-dropped frames)
    # Map original indices to output positions
    orig_to_out: Dict[int, int] = {}
    out_pos = 0
    for orig_i in range(len(frames)):
        if orig_i not in drops:
            orig_to_out[orig_i] = out_pos
            out_pos += 1

    # Insert in reverse order to avoid index shifting
    for after_orig, frame in sorted(insertions, key=lambda x: x[0], reverse=True):
        insert_pos = orig_to_out.get(after_orig, len(result) - 1) + 1
        result.insert(insert_pos, frame)

    # Sort by time to maintain log order
    result.sort(key=lambda f: f.get("time", 0.0))
    return result
