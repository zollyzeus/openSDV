"""Raw SocketCAN I/O (Linux). Classic CAN (8 bytes), CAN FD (up to 64 bytes) and CAN XL (up to 2048 bytes).

Standard 11-bit IDs and extended 29-bit IDs are supported. The kernel delivers classic frames as 16-byte
records and FD frames as 72-byte records on a socket with CAN_RAW_FD_FRAMES set; CAN XL frames are
2060-byte records on a socket with CAN_RAW_XL_FRAMES set. decode_full() handles all three formats.
"""
import socket
import struct

# linux/can/raw.h constants that the stdlib does not export
SOL_CAN_RAW = 101
CAN_RAW_RECV_OWN_MSGS = 4
CAN_RAW_FD_FRAMES = 5
CAN_RAW_XL_FRAMES = 7       # Linux 6.2+ — enables CAN XL frame reception/transmission
CAN_EFF_FLAG = 0x80000000

CANFD_BRS = 0x01
CANFD_ESI = 0x02

# CAN XL frame flags (linux/can/canxl.h)
CANXL_XLF = 0x80            # XL format indicator (must be set in flags field)
CANXL_SEC = 0x02            # Simple Extended Content bit
CANXL_MAX_DLEN = 2048       # maximum CAN XL payload

FD_LENGTHS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64)

_FRAME = struct.Struct("=IB3x8s")               # classic: can_id, dlc, pad, data
_FD_FRAME = struct.Struct("=IBBBB64s")          # fd: can_id, len, flags, res, res, data
_XL_FRAME = struct.Struct("=IBBHI2048s")        # xl: prio, flags, sdt, len, af, data


def encode(can_id, data):
    if len(data) > 8:
        raise ValueError("classic CAN payload is at most 8 bytes; use encode_fd for CAN FD")
    return _FRAME.pack(_id_bits(can_id), len(data), bytes(data).ljust(8, b"\0"))


def fd_padded_length(n):
    for length in FD_LENGTHS:
        if length >= n:
            return length
    raise ValueError("CAN FD payload is at most 64 bytes")


def encode_fd(can_id, data, brs=False, esi=False):
    length = fd_padded_length(len(data))
    flags = (CANFD_BRS if brs else 0) | (CANFD_ESI if esi else 0)
    return _FD_FRAME.pack(_id_bits(can_id), length, flags, 0, 0, bytes(data).ljust(64, b"\0"))


def encode_xl(prio, data, sdt=0, af=0, sec=False):
    """Pack a CAN XL frame (Linux 6.2+). prio: 11-bit priority, data: 1-2048 bytes."""
    if not 1 <= len(data) <= CANXL_MAX_DLEN:
        raise ValueError(f"CAN XL payload must be 1-{CANXL_MAX_DLEN} bytes")
    prio_field = int(prio) & 0x7FF  # 11-bit priority
    flags = CANXL_XLF | (CANXL_SEC if sec else 0)
    return _XL_FRAME.pack(prio_field, flags, sdt & 0xFF, len(data), af & 0xFFFFFFFF,
                          bytes(data).ljust(CANXL_MAX_DLEN, b"\0"))


def _id_bits(can_id):
    return (can_id & 0x1FFFFFFF) | (CAN_EFF_FLAG if can_id > 0x7FF else 0)


def decode(raw):
    can_id, data, _ = decode_full(raw)
    return can_id, data


def decode_full(raw):
    """Returns (can_id, data, fd_flags). fd_flags is None for classic frames.

    For CAN XL frames (2060 bytes), returns (prio, data, xl_flags) where xl_flags is a
    dict with keys: flags, sdt, af. The prio field is the 11-bit XL priority.
    """
    if len(raw) == _XL_FRAME.size:
        prio, flags, sdt, length, af, data = _XL_FRAME.unpack(raw)
        return prio & 0x7FF, data[:length], {"flags": flags, "sdt": sdt, "af": af, "xl": True}
    if len(raw) == _FD_FRAME.size:
        can_id, length, flags, _, _, data = _FD_FRAME.unpack(raw)
        return can_id & 0x1FFFFFFF, data[:length], flags
    can_id, dlc, data = _FRAME.unpack(raw[:_FRAME.size])
    return can_id & 0x1FFFFFFF, data[:dlc], None


def open_socket(channel, recv_own=False, timeout=0.2, fd=False, xl=False):
    """Open a SocketCAN socket. fd=True enables FD frames, xl=True enables XL frames (Linux 6.2+).

    XL mode implies FD mode (the kernel requires both options to be set).
    """
    sock = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    sock.setsockopt(SOL_CAN_RAW, CAN_RAW_RECV_OWN_MSGS, 1 if recv_own else 0)
    if fd or xl:
        sock.setsockopt(SOL_CAN_RAW, CAN_RAW_FD_FRAMES, 1)
    if xl:
        sock.setsockopt(SOL_CAN_RAW, CAN_RAW_XL_FRAMES, 1)
    sock.bind((channel,))
    sock.settimeout(timeout)
    return sock


RECV_SIZE = _XL_FRAME.size  # buffer large enough for classic, FD, and XL frames
