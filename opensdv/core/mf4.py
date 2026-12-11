"""ASAM MDF4 (.mf4) bus-logging writer for CAN frames, classic and FD.

Unlike the hand-written BLF writer (`core/blf.py`), this uses `asammdf` (a real MDF4
implementation) rather than hand-rolled binary blocks: MDF4 is a general-purpose, chunked
binary container, and getting its block structure right by hand is not worth the risk the way
BLF's much simpler fixed layout was.

The channel group follows ASAM's standard CAN bus-logging convention (`CAN_DataFrame.*` channel
names, a `SourceInformation` block tagged as a CAN bus source) so the file is not just readable
by asammdf, but by any ASAM-compliant tool (CANape, CANoe, MDA) as a real CAN trace, not a bag of
unrelated numeric channels. This is why MF4 is worth having alongside ASC/CSV/BLF: BLF is a
Vector-proprietary format with no CAN FD support in this platform's writer, and ASC/CSV are text.
MF4 is an open ASAM standard, natively supports CAN FD, and is read by a far broader tool
ecosystem (CANape, MATLAB, dSPACE, and others, not just Vector tools and python-can).

DataBytes is stored at a fixed 64-byte width (classic frames zero-padded past their real DLC);
DataLength/DLC carry the true length. BRS and ESI are written as CAN_DataFrame.BRS/ESI, sourced
from the trace entry's real flags (core/trace.py decodes both from the kernel's CAN FD frame
flags byte on receive, and core/nodes.py sets both on transmit: BRS from the TX spec, ESI from
the transmitting node's own ISO 11898-1 error state). Both are always 0 for classic frames, which
don't carry either bit.
"""
import numpy as np
from asammdf import MDF, Signal
from asammdf.blocks.source_utils import Source
from asammdf.blocks.v4_constants import BUS_TYPE_CAN, SOURCE_BUS


def write_frames(path, frames, channel_names=None):
    """frames: [{'time': unix_seconds, 'channel': 'vcan0', 'id': int, 'data': hex str, 'fd': bool,
    'brs': bool, 'esi': bool}] in time order. channel_names: optional {name: bus_channel_number},
    assigned in encounter order if not given (bus channel 0 upward), matching core/blf.py's
    channel-numbering convention."""
    channel_names = dict(channel_names or {})
    for f in frames:
        channel_names.setdefault(f.get("channel", "vcan0"), len(channel_names))

    t = np.array([f["time"] for f in frames], dtype="f8") if frames else np.array([], dtype="f8")
    ids = np.array([int(f["id"]) for f in frames], dtype="u4")
    data_bytes = [bytes.fromhex(f["data"]) for f in frames]
    dlc = np.array([len(d) for d in data_bytes], dtype="u1")
    databytes = np.array([list(d.ljust(64, b"\x00")[:64]) for d in data_bytes], dtype=np.uint8) \
        if frames else np.zeros((0, 64), dtype=np.uint8)
    edl = np.array([1 if f.get("fd") else 0 for f in frames], dtype="u1")
    brs = np.array([1 if f.get("brs") else 0 for f in frames], dtype="u1")
    esi = np.array([1 if f.get("esi") else 0 for f in frames], dtype="u1")
    bus = np.array([channel_names[f.get("channel", "vcan0")] for f in frames], dtype="u1")

    source = Source(name="CAN", path="CAN", comment="", source_type=SOURCE_BUS, bus_type=BUS_TYPE_CAN)
    signals = [
        Signal(ids, t, name="CAN_DataFrame.ID", source=source),
        Signal(dlc, t, name="CAN_DataFrame.DLC", source=source),
        Signal(databytes, t, name="CAN_DataFrame.DataBytes", source=source),
        Signal(edl, t, name="CAN_DataFrame.EDL", source=source),
        Signal(brs, t, name="CAN_DataFrame.BRS", source=source),
        Signal(esi, t, name="CAN_DataFrame.ESI", source=source),
        Signal(bus, t, name="CAN_DataFrame.BusChannel", source=source),
    ]

    mdf = MDF(version="4.10")
    mdf.append(signals, comment="CAN_DataFrame", common_timebase=True)
    mdf.save(str(path), overwrite=True)
    return {"frames": len(frames), "channels": channel_names}
