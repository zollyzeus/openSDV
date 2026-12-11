"""Real-bus corpus compare: validate openSDV log output against a reference frame stream.

Reads an openSDV-written BLF file and compares it against a reference frame list (which
may come from candump, csv_logger, a previous BLF recording, or a synthetic fixture).

Comparison criteria:
  - Frame count match (exact).
  - All CAN IDs present in the reference appear at least once in the recording.
  - Timing deltas within tolerance (optional, default 10 ms per frame).

Usage::

    from opensdv.core.real_bus_corpus import compare_logs

    reference = [
        {"time": 0.001, "id": 0x100, "data": "DEADBEEF"},
        {"time": 0.002, "id": 0x200, "data": "CAFEBABE"},
    ]
    result = compare_logs(reference, "/tmp/out.blf")
    if result["match"]:
        print("PASS")
    else:
        print("FAIL:", result)
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional


def compare_logs(reference: List[Dict[str, Any]],
                 blf_path: str,
                 timing_tolerance_ms: float = 50.0,
                 check_timing: bool = False) -> Dict[str, Any]:
    """Compare a reference frame list against a BLF recording.

    Parameters
    ----------
    reference : list of frame dicts
        Ground-truth frames.  Required keys: ``id``.  Optional: ``time``, ``data``.
    blf_path : str
        Path to the BLF file to compare against (written by core/blf.write_frames).
    timing_tolerance_ms : float
        Max allowed delta in milliseconds between corresponding frame timestamps
        (only checked when ``check_timing=True``).
    check_timing : bool
        When True, also verify that the i-th frame's relative timestamp is within
        tolerance of the reference.  Disabled by default to allow async recordings
        where timing naturally differs.

    Returns
    -------
    dict with:
        match           bool — True if all checks passed
        frame_count_ref int
        frame_count_got int
        id_mismatch     list of CAN IDs present in reference but absent in recording
        timing_errors   list of (index, expected_delta_s, got_delta_s) if check_timing
        message         str — human-readable summary
    """
    result: Dict[str, Any] = {
        "match": False,
        "frame_count_ref": len(reference),
        "frame_count_got": 0,
        "id_mismatch": [],
        "timing_errors": [],
        "message": "",
    }

    # Read back the BLF recording
    try:
        import can
        recorded = list(can.BLFReader(blf_path))
    except ImportError:
        result["message"] = "python-can not available; install it to compare BLF logs"
        return result
    except Exception as exc:
        result["message"] = f"BLF read failed: {exc}"
        return result

    result["frame_count_got"] = len(recorded)

    # Check frame count
    if len(recorded) != len(reference):
        result["message"] = (
            f"frame count mismatch: reference={len(reference)}, recording={len(recorded)}")
        # Still check IDs

    # Check that every reference CAN ID appears in the recording
    recorded_ids = {f.arbitration_id for f in recorded}
    for ref_frame in reference:
        rid = int(ref_frame["id"]) & 0x1FFFFFFF
        if rid not in recorded_ids:
            if rid not in result["id_mismatch"]:
                result["id_mismatch"].append(rid)

    # Optional timing check
    if check_timing and len(recorded) == len(reference):
        tol = timing_tolerance_ms / 1000.0
        ref_start = reference[0].get("time", 0.0) if reference else 0.0
        rec_start = recorded[0].timestamp if recorded else 0.0
        for i, (ref_f, rec_f) in enumerate(zip(reference, recorded)):
            ref_delta = ref_f.get("time", ref_start) - ref_start
            rec_delta = rec_f.timestamp - rec_start
            diff = abs(ref_delta - rec_delta)
            if diff > tol:
                result["timing_errors"].append((i, ref_delta, rec_delta))

    # Overall pass / fail
    all_ok = (
        len(result["id_mismatch"]) == 0
        and len(result["timing_errors"]) == 0
        and result["frame_count_got"] == result["frame_count_ref"]
    )
    result["match"] = all_ok
    if all_ok:
        result["message"] = "OK"
    elif not result["message"]:
        parts = []
        if result["id_mismatch"]:
            parts.append(f"missing IDs: {[hex(x) for x in result['id_mismatch']]}")
        if result["timing_errors"]:
            parts.append(f"{len(result['timing_errors'])} timing errors")
        result["message"] = "; ".join(parts)
    return result


def parse_candump(text: str) -> List[Dict[str, Any]]:
    """Parse candump -ta output into a list of frame dicts.

    candump -ta format::
        (1700000000.001000)  vcan0  100   [4]  DE AD BE EF

    Returns frame dicts compatible with compare_logs() and blf.write_frames().
    """
    import re
    frames = []
    pattern = re.compile(
        r"\(\s*([\d.]+)\s*\)\s+(\S+)\s+([0-9A-Fa-f]+)\s+\[(\d+)\]\s+((?:[0-9A-Fa-f]{2}\s*)*)")
    for line in text.splitlines():
        m = pattern.match(line.strip())
        if not m:
            continue
        ts = float(m.group(1))
        channel = m.group(2)
        can_id = int(m.group(3), 16)
        data_hex = m.group(5).replace(" ", "").upper()
        frames.append({"time": ts, "channel": channel, "id": can_id, "data": data_hex})
    return frames
