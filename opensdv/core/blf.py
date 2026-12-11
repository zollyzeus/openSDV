"""Vector BLF (Binary Logging Format) writer for CAN frames.

Layout follows the public BLF structure: 144-byte file header ("LOGG"), then "LOBJ" objects with
nanosecond timestamps, grouped into zlib-compressed LOG_CONTAINER objects (type 10).

Supported object types:
  CAN_MESSAGE (type 1): classic CAN frames up to 8 bytes
  CAN_FD_MESSAGE_64 (type 86): CAN FD frames up to 64 bytes
  CAN_ERROR_EXT (type 73): CAN error frames with ECC and flags
  LOG_CONTAINER (type 10): compressed container for other objects

Verified by reading back with python-can's BLFReader in the test suite.
"""
import datetime
import struct
import time
import zlib

FILE_HEADER_STRUCT = struct.Struct("<4sLBBBBBBBBQQLL8H8H")
FILE_HEADER_SIZE = 144
OBJ_HEADER_BASE_STRUCT = struct.Struct("<4sHHLL")
OBJ_HEADER_V1_STRUCT = struct.Struct("<LHHQ")
LOG_CONTAINER_STRUCT = struct.Struct("<H6xL4x")
CAN_MSG_STRUCT = struct.Struct("<HBBL8s")
# CAN_FD_MESSAGE_64: channel(H) dlc(B) flags(B) arb_id(I) frame_ns(I) bit_count(I)
#                    dir(b) reserved(b) valid_bytes(H) reserved2(6s) data(64s)
CAN_FD_MSG64_STRUCT = struct.Struct("<HBBIIIbbH6s64s")
# CAN_ERROR_EXT: channel(H) dlc(H) flags(H) ecc(I) position(I) length_code(Q)
CAN_ERROR_EXT_STRUCT = struct.Struct("<HHHIIQ")
CAN_MESSAGE, LOG_CONTAINER = 1, 10
CAN_FD_MESSAGE_64 = 86
CAN_ERROR_EXT = 73
TIME_ONE_NANS = 0x2
ZLIB_DEFLATE = 2
CAN_MSG_EXT = 0x80000000
# CAN FD flags: bit 12 = EDL (FD frame), bit 13 = BRS (bit rate switch), bit 14 = ESI
CAN_FD_FLAG_EDL = 0x0001  # in dlc flags byte: FD Extended Data Length
CAN_FD_FLAG_BRS = 0x0002  # bit rate switch
CAN_FD_FLAG_ESI = 0x0004  # error state indicator
CONTAINER_LIMIT = 128 * 1024
# CAN FD DLC encoding: bytes → DLC code (ISO 11898-1 Table A.2)
_FD_LEN_TO_DLC = {0:0, 1:1, 2:2, 3:3, 4:4, 5:5, 6:6, 7:7, 8:8,
                  12:9, 16:10, 20:11, 24:12, 32:13, 48:14, 64:15}


def _bytes_to_dlc(n: int) -> int:
    return _FD_LEN_TO_DLC.get(n, min(_FD_LEN_TO_DLC, key=lambda k: abs(k - n) if k >= n else float("inf")))


def _systemtime(ts):
    if ts is None:
        return (0,) * 8
    t = datetime.datetime.fromtimestamp(round(ts, 3), tz=datetime.timezone.utc)
    return (t.year, t.month, t.isoweekday() % 7, t.day, t.hour, t.minute, t.second, t.microsecond // 1000)


def write_frames(path, frames, channel_names=None):
    """frames: [{'time': unix_seconds, 'channel': 'vcan0', 'id': int, 'data': hex str}] in time order."""
    channel_names = channel_names or {}
    channels = {}
    objects, buffered, container_chunks = [], [], []
    start = frames[0]["time"] if frames else None
    stop = frames[-1]["time"] if frames else None
    obj_count = 0
    uncompressed_total = 0

    def chan_number(name):
        if name not in channels:
            channels[name] = len(channels) + 1  # BLF channels are numbered from 1
        return channels[name]

    def flush():
        nonlocal buffered, uncompressed_total
        if not buffered:
            return
        raw = b"".join(buffered)
        buffered = []
        data = zlib.compress(raw, 6)
        obj_size = OBJ_HEADER_BASE_STRUCT.size + LOG_CONTAINER_STRUCT.size + len(data)
        chunk = (OBJ_HEADER_BASE_STRUCT.pack(b"LOBJ", OBJ_HEADER_BASE_STRUCT.size, 1, obj_size, LOG_CONTAINER)
                 + LOG_CONTAINER_STRUCT.pack(ZLIB_DEFLATE, len(raw)) + data + b"\x00" * (obj_size % 4))
        container_chunks.append(chunk)
        uncompressed_total += OBJ_HEADER_BASE_STRUCT.size + LOG_CONTAINER_STRUCT.size + len(raw)

    buffered_size = 0
    for f in frames:
        can_id = int(f["id"])
        raw_data = bytes.fromhex(f["data"]) if f.get("data") else b""
        is_fd = bool(f.get("fd", False))
        is_error = bool(f.get("error", False))
        brs = bool(f.get("brs", False))
        esi = bool(f.get("esi", False))
        chan = chan_number(f.get("channel", "vcan0"))
        ts_ns = max(int(round((f["time"] - start) * 1e9)), 0)
        header_size = OBJ_HEADER_BASE_STRUCT.size + OBJ_HEADER_V1_STRUCT.size

        if is_error:
            # CAN_ERROR_EXT: encode as error frame with ECC from data byte 0 (if present)
            ecc = raw_data[0] if raw_data else 0
            flags = f.get("error_flags", 0)
            payload = CAN_ERROR_EXT_STRUCT.pack(chan, 0, flags, ecc, 0, 0)
            obj_type = CAN_ERROR_EXT
        elif is_fd:
            fd_flags = CAN_FD_FLAG_EDL
            if brs:
                fd_flags |= CAN_FD_FLAG_BRS
            if esi:
                fd_flags |= CAN_FD_FLAG_ESI
            if can_id > 0x7FF:
                can_id |= CAN_MSG_EXT
            dlc = _bytes_to_dlc(len(raw_data))
            data64 = raw_data[:64].ljust(64, b"\x00")
            payload = CAN_FD_MSG64_STRUCT.pack(
                chan, dlc, fd_flags, can_id, 0, 0, 0, 0,
                len(raw_data), b"\x00" * 6, data64)
            obj_type = CAN_FD_MESSAGE_64
        else:
            if can_id > 0x7FF:
                can_id |= CAN_MSG_EXT
            payload = CAN_MSG_STRUCT.pack(chan, 0, len(raw_data), can_id,
                                          raw_data[:8].ljust(8, b"\x00"))
            obj_type = CAN_MESSAGE

        obj_size = header_size + len(payload)
        obj = (OBJ_HEADER_BASE_STRUCT.pack(b"LOBJ", header_size, 1, obj_size, obj_type)
               + OBJ_HEADER_V1_STRUCT.pack(TIME_ONE_NANS, 0, 0, ts_ns) + payload
               + b"\x00" * ((-obj_size) % 4))
        buffered.append(obj)
        buffered_size += len(obj)
        obj_count += 1
        if buffered_size >= CONTAINER_LIMIT:
            flush()
            buffered_size = 0
    flush()

    body = b"".join(container_chunks)
    header = FILE_HEADER_STRUCT.pack(
        b"LOGG", FILE_HEADER_SIZE, 0, 0, 0, 0, 2, 6, 8, 1,
        FILE_HEADER_SIZE + len(body), FILE_HEADER_SIZE + uncompressed_total, obj_count, 0,
        *_systemtime(start or time.time()), *_systemtime(stop or time.time()))
    with open(path, "wb") as f:
        f.write(header + b"\x00" * (FILE_HEADER_SIZE - FILE_HEADER_STRUCT.size))
        f.write(body)
    return {"objects": obj_count, "channels": channels, "bytes": FILE_HEADER_SIZE + len(body)}
