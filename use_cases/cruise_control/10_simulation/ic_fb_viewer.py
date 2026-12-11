#!/usr/bin/env python3
"""
ic_fb_viewer.py — QMP memsave-based framebuffer viewer for the IC ECU.

Since ic_display.elf uses backend_ram (no CRTC), QEMU's SDL/GTK display shows
nothing.  This script connects to QEMU's QMP socket, polls the guest RAM at
IC_FB_BASE, decodes the RGB565 framebuffer, and saves each changed frame as a
PNG file and also prints a small ASCII summary to stdout.

Usage (run alongside ic_bridge.py):
    python3 ic_fb_viewer.py --qmp /tmp/ic_qmp.sock --out-dir /tmp/ic_frames
"""
from __future__ import annotations
import argparse
import json
import os
import socket
import struct
import time


IC_FB_BASE   = 0x05000000
IC_FB_WIDTH  = 1920
IC_FB_HEIGHT = 720
IC_FB_SIZE   = IC_FB_WIDTH * IC_FB_HEIGHT * 2


# ── QMP helpers ──────────────────────────────────────────────────────────────

def _qmp_recv(s: socket.socket):
    buf = b""
    s.settimeout(5)
    while True:
        try:
            buf += s.recv(65536)
        except socket.timeout:
            break
        try:
            return json.loads(buf)
        except json.JSONDecodeError:
            pass
    return None


def _qmp_send(s: socket.socket, cmd: str, **args):
    req = json.dumps({"execute": cmd, "arguments": args}).encode() + b"\n"
    s.sendall(req)


def qmp_connect(sock_path: str, timeout_s: float = 30.0) -> socket.socket:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            s.connect(sock_path)
            _qmp_recv(s)                    # greeting
            _qmp_send(s, "qmp_capabilities")
            _qmp_recv(s)                    # ack
            return s
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() > deadline:
                raise TimeoutError(f"QMP socket {sock_path} never appeared")
            time.sleep(0.3)


def memsave(s: socket.socket, addr: int, size: int, out_path: str):
    _qmp_send(s, "memsave", val=addr, size=size, filename=out_path)
    _qmp_recv(s)
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        if os.path.exists(out_path) and os.path.getsize(out_path) >= size:
            return
        time.sleep(0.05)
    raise TimeoutError(f"memsave to {out_path} timed out")


# ── Framebuffer helpers ──────────────────────────────────────────────────────

def decode_rgb565(raw: bytes):
    """Return (H, W, 3) uint8 RGB ndarray from HMI_RGB565 raw bytes."""
    import numpy as np
    arr = np.frombuffer(raw, dtype="<u2").reshape(IC_FB_HEIGHT, IC_FB_WIDTH)
    r = ((arr & 0x001F) << 3).astype("u1")
    g = ((arr >> 5) & 0x3F).astype("u1")
    b = ((arr >> 11) & 0x1F).astype("u1")
    return r, g, b


def save_png(r, g, b, path: str):
    """Write a minimal PNG from RGB channel arrays using only stdlib."""
    import zlib, struct as st
    h, w = r.shape
    rows = []
    for y in range(h):
        row = bytearray([0])         # filter byte = None
        for x in range(w):
            row += bytes([r[y, x], g[y, x], b[y, x]])
        rows.append(bytes(row))
    raw_data = b"".join(rows)
    compressed = zlib.compress(raw_data, 1)

    def chunk(tag: bytes, data: bytes) -> bytes:
        c = tag + data
        return st.pack(">I", len(data)) + c + st.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = chunk(b"IHDR", st.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    idat = chunk(b"IDAT", compressed)
    iend = chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(sig + ihdr + idat + iend)


def ascii_thumbnail(r, g, b, cols=80, rows=18) -> str:
    """Very small ASCII thumbnail: sample every nth pixel."""
    import numpy as np
    h, w = r.shape
    xs = [int(x * w / cols) for x in range(cols)]
    ys = [int(y * h / rows) for y in range(rows)]
    ramp = " .:-=+*#%@"
    lines = []
    for y in ys:
        line = ""
        for x in xs:
            lum = (int(r[y, x]) * 299 + int(g[y, x]) * 587 + int(b[y, x]) * 114) // 1000
            line += ramp[lum * (len(ramp) - 1) // 255]
        lines.append(line)
    return "\n".join(lines)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qmp", default="/tmp/ic_qmp.sock")
    ap.add_argument("--out-dir", default="/tmp/ic_frames")
    ap.add_argument("--interval", type=float, default=1.0,
                    help="seconds between QMP dumps (default 1.0)")
    ap.add_argument("--frames", type=int, default=30,
                    help="how many frames to capture (default 30)")
    ap.add_argument("--ascii", action="store_true",
                    help="print ASCII thumbnail of each frame")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    print(f"Connecting to QMP socket {args.qmp} ...")
    s = qmp_connect(args.qmp)
    print(f"Connected. Saving {args.frames} frames every {args.interval:.1f}s to {args.out_dir}/")

    try:
        import numpy as np
        have_numpy = True
    except ImportError:
        have_numpy = False

    prev_hash = None
    saved = 0
    for i in range(args.frames):
        raw_path = os.path.join(args.out_dir, f"frame_{i:04d}.raw")
        try:
            memsave(s, IC_FB_BASE, IC_FB_SIZE, raw_path)
        except TimeoutError as e:
            print(f"  frame {i}: {e}")
            time.sleep(args.interval)
            continue

        raw = open(raw_path, "rb").read()
        cur_hash = hash(raw)
        changed = (cur_hash != prev_hash)
        prev_hash = cur_hash

        if have_numpy and changed:
            import numpy as np
            r, g, b = decode_rgb565(raw)
            png_path = os.path.join(args.out_dir, f"frame_{i:04d}.png")
            save_png(r, g, b, png_path)
            saved += 1
            print(f"  frame {i:3d}  {'CHANGED' if changed else 'same   '}  → {png_path}")
            if args.ascii:
                print(ascii_thumbnail(r, g, b))
                print()
        else:
            status = "CHANGED (raw only)" if changed else "same"
            print(f"  frame {i:3d}  {status}")

        os.unlink(raw_path)
        time.sleep(args.interval)

    s.close()
    print(f"\nDone. {saved} PNG frames written to {args.out_dir}/")


if __name__ == "__main__":
    main()
