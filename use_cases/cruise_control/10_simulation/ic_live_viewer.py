#!/usr/bin/env python3
"""
ic_live_viewer.py — live framebuffer viewer for the IC ECU (backend_ram).

Opens a Tk window that polls the IC QEMU's guest RAM via QMP memsave every
REFRESH_MS milliseconds and displays the decoded RGB565 framebuffer.

Usage:
    python3 ic_live_viewer.py [--qmp /tmp/cc_ic_qmp.sock] [--refresh 500]

Run this in a separate terminal alongside run_ic_display.sh or the manual
launch below, then inject signals with cansend / the UART bridge to see the
IC display update live.
"""
from __future__ import annotations
import argparse
import json
import os
import socket
import sys
import time
import tkinter as tk
from tkinter import ttk

import numpy as np
from PIL import Image, ImageTk

# ── IC framebuffer constants ─────────────────────────────────────────────────
IC_FB_BASE   = 0x05000000
IC_FB_WIDTH  = 1920
IC_FB_HEIGHT = 720
IC_FB_SIZE   = IC_FB_WIDTH * IC_FB_HEIGHT * 2  # RGB565, 2 bytes/px


# ── QMP helpers ──────────────────────────────────────────────────────────────

def _qmp_recv(s: socket.socket):
    buf = b""
    s.settimeout(5)
    while True:
        try:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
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
    s.settimeout(5)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            s.connect(sock_path)
            _qmp_recv(s)                        # QMP greeting
            _qmp_send(s, "qmp_capabilities")
            _qmp_recv(s)                        # ack
            return s
        except (FileNotFoundError, ConnectionRefusedError, OSError):
            if time.monotonic() > deadline:
                raise TimeoutError(f"QMP socket {sock_path!r} never appeared")
            time.sleep(0.3)


def memsave_raw(qmp: socket.socket, tmp_path: str) -> bytes | None:
    """Dump IC framebuffer via QMP memsave; return raw bytes or None on error."""
    try:
        _qmp_send(qmp, "memsave", val=IC_FB_BASE, size=IC_FB_SIZE, filename=tmp_path)
        _qmp_recv(qmp)
    except OSError:
        return None
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if os.path.exists(tmp_path) and os.path.getsize(tmp_path) >= IC_FB_SIZE:
            break
        time.sleep(0.02)
    try:
        data = open(tmp_path, "rb").read()
        os.unlink(tmp_path)
        return data if len(data) >= IC_FB_SIZE else None
    except OSError:
        return None


def decode_rgb565(raw: bytes) -> Image.Image:
    """Decode HMI_RGB565 raw bytes to a PIL Image."""
    arr = np.frombuffer(raw[:IC_FB_SIZE], dtype="<u2").reshape(IC_FB_HEIGHT, IC_FB_WIDTH)
    # HMI_RGB565 layout: blue[15:11] green[10:5] red[4:0]
    r = ((arr & 0x001F) << 3).astype(np.uint8)
    g = ((arr >> 5) & 0x3F).astype(np.uint8)
    b = ((arr >> 11) & 0x1F).astype(np.uint8)
    rgb = np.stack([r, g, b], axis=-1)
    return Image.fromarray(rgb, "RGB")


# ── Tk live viewer ───────────────────────────────────────────────────────────

class LiveViewer:
    SCALE_STEPS = [0.25, 0.33, 0.50, 0.67, 1.0]

    def __init__(self, qmp_path: str, refresh_ms: int):
        self.qmp_path    = qmp_path
        self.refresh_ms  = refresh_ms
        self.qmp: socket.socket | None = None
        self.scale_idx   = 1  # default 0.33
        self.frame_count = 0
        self.tmp_path    = "/tmp/_ic_live_fb.raw"
        self._last_hash  = None

        self.root = tk.Tk()
        self.root.title("openSDV IC Live Viewer — backend_ram @ 1920×720")
        self.root.configure(bg="#0d0f12")

        # ── toolbar ──
        toolbar = tk.Frame(self.root, bg="#15181e", pady=4)
        toolbar.pack(fill=tk.X)

        self.status_var = tk.StringVar(value="Connecting…")
        tk.Label(toolbar, textvariable=self.status_var, bg="#15181e", fg="#8891a8",
                 font=("Courier", 10), padx=8).pack(side=tk.LEFT)

        for label, idx in [("25%", 0), ("33%", 1), ("50%", 2), ("67%", 3), ("100%", 4)]:
            tk.Button(toolbar, text=label, command=lambda i=idx: self._set_scale(i),
                      bg="#1c2029", fg="#e8eaf0", relief=tk.FLAT, padx=6, pady=2,
                      font=("Courier", 9)).pack(side=tk.RIGHT, padx=2)

        tk.Label(toolbar, text="ZOOM:", bg="#15181e", fg="#667085",
                 font=("Courier", 9)).pack(side=tk.RIGHT, padx=4)

        # ── canvas ──
        scale = self.SCALE_STEPS[self.scale_idx]
        self.canvas = tk.Canvas(self.root,
                                width=int(IC_FB_WIDTH * scale),
                                height=int(IC_FB_HEIGHT * scale),
                                bg="#000000", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self._img_id = self.canvas.create_image(0, 0, anchor=tk.NW)

        # ── status bar ──
        sb = tk.Frame(self.root, bg="#0d0f12", pady=2)
        sb.pack(fill=tk.X)
        self.fps_var = tk.StringVar(value="")
        tk.Label(sb, textvariable=self.fps_var, bg="#0d0f12", fg="#667085",
                 font=("Courier", 9), padx=8).pack(side=tk.LEFT)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._prev_t = time.monotonic()

        # start connection + poll loop
        self.root.after(100, self._connect)

    def _set_scale(self, idx: int):
        self.scale_idx = idx
        scale = self.SCALE_STEPS[idx]
        w, h = int(IC_FB_WIDTH * scale), int(IC_FB_HEIGHT * scale)
        self.canvas.config(width=w, height=h)
        self.root.geometry("")  # let Tk resize

    def _connect(self):
        try:
            self.qmp = qmp_connect(self.qmp_path, timeout_s=0.5)
            self.status_var.set(f"Connected · QMP {self.qmp_path}")
            self.root.after(self.refresh_ms, self._poll)
        except TimeoutError:
            self.status_var.set(f"Waiting for QMP socket: {self.qmp_path}")
            self.root.after(500, self._connect)

    def _poll(self):
        t0 = time.monotonic()
        raw = memsave_raw(self.qmp, self.tmp_path)
        if raw is None:
            self.status_var.set("QMP disconnected — retrying…")
            self.qmp = None
            self.root.after(1000, self._connect)
            return

        cur_hash = hash(raw)
        if cur_hash != self._last_hash:
            self._last_hash = cur_hash
            self.frame_count += 1
            img = decode_rgb565(raw)
            scale = self.SCALE_STEPS[self.scale_idx]
            w, h = int(IC_FB_WIDTH * scale), int(IC_FB_HEIGHT * scale)
            img = img.resize((w, h), Image.BILINEAR)
            tk_img = ImageTk.PhotoImage(img)
            self.canvas.itemconfig(self._img_id, image=tk_img)
            self.canvas._tk_img = tk_img  # keep ref

        elapsed = time.monotonic() - t0
        fps_str = f"frame #{self.frame_count}  |  poll {elapsed*1000:.0f} ms  |  {self.refresh_ms} ms interval"
        self.fps_var.set(fps_str)
        self.root.after(self.refresh_ms, self._poll)

    def _on_close(self):
        if self.qmp:
            try:
                self.qmp.close()
            except OSError:
                pass
        try:
            os.unlink(self.tmp_path)
        except OSError:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ── main ─────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Live IC framebuffer viewer via QMP memsave")
    ap.add_argument("--qmp", default="/tmp/cc_ic_qmp.sock",
                    help="Path to QEMU QMP Unix socket (default: /tmp/cc_ic_qmp.sock)")
    ap.add_argument("--refresh", type=int, default=250,
                    help="Refresh interval in ms (default: 250 = ~4 fps)")
    args = ap.parse_args()

    print(f"IC Live Viewer — connecting to {args.qmp} (refresh {args.refresh} ms)")
    print("Zoom: use the buttons in the toolbar (default 33%)")
    print()
    viewer = LiveViewer(args.qmp, args.refresh)
    viewer.run()


if __name__ == "__main__":
    main()
