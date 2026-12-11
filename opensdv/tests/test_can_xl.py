"""Tests for CAN XL encode/decode (C2). No hardware needed — pure struct tests."""
import pytest
from opensdv.core.can_io import (
    CANXL_MAX_DLEN, CANXL_XLF, CANXL_SEC,
    CAN_RAW_XL_FRAMES,
    encode_xl, decode_full,
    _XL_FRAME,
)


def test_encode_xl_basic_roundtrip():
    prio = 0x1A5
    payload = b"\xDE\xAD\xBE\xEF"
    raw = encode_xl(prio, payload)
    assert len(raw) == _XL_FRAME.size
    p, data, meta = decode_full(raw)
    assert p == prio
    assert data == payload
    assert isinstance(meta, dict) and meta.get("xl") is True


def test_encode_xl_flags_set():
    raw = encode_xl(0x1, b"\x00", sec=True)
    _, _, meta = decode_full(raw)
    assert meta["flags"] & CANXL_XLF  # XLF always set
    assert meta["flags"] & CANXL_SEC   # SEC set when requested


def test_encode_xl_flags_no_sec():
    raw = encode_xl(0x1, b"\x00", sec=False)
    _, _, meta = decode_full(raw)
    assert meta["flags"] & CANXL_XLF
    assert not (meta["flags"] & CANXL_SEC)


def test_encode_xl_sdt_roundtrip():
    raw = encode_xl(0x7FF, b"\xAB", sdt=0x11)
    _, _, meta = decode_full(raw)
    assert meta["sdt"] == 0x11


def test_encode_xl_af_roundtrip():
    raw = encode_xl(0x1, b"\x01", af=0xDEADBEEF)
    _, _, meta = decode_full(raw)
    assert meta["af"] == 0xDEADBEEF


def test_encode_xl_max_payload():
    data = bytes(range(256)) * 8  # 2048 bytes
    raw = encode_xl(0x0FF, data)
    _, out, meta = decode_full(raw)
    assert out == data


def test_encode_xl_payload_too_large():
    with pytest.raises(ValueError, match="CAN XL payload"):
        encode_xl(0x1, b"\x00" * (CANXL_MAX_DLEN + 1))


def test_encode_xl_empty_payload_rejected():
    with pytest.raises(ValueError):
        encode_xl(0x1, b"")


def test_decode_full_xl_vs_fd_vs_classic():
    from opensdv.core.can_io import encode, encode_fd
    classic_raw = encode(0x123, b"\x01\x02")
    fd_raw = encode_fd(0x456, b"\xAB" * 32, brs=True)
    xl_raw = encode_xl(0x789, b"\xCD" * 100)

    cid, cdata, cflags = decode_full(classic_raw)
    assert cid == 0x123 and cdata == b"\x01\x02" and cflags is None

    fid, fdata, fflags = decode_full(fd_raw)
    assert fid == 0x456 and fdata == b"\xAB" * 32 and isinstance(fflags, int)

    xid, xdata, xflags = decode_full(xl_raw)
    assert xid == 0x789 & 0x7FF and xdata == b"\xCD" * 100
    assert isinstance(xflags, dict) and xflags["xl"] is True


def test_can_raw_xl_frames_constant():
    assert CAN_RAW_XL_FRAMES == 7
