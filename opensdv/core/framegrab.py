"""FrameGrabber — capture screenshots from a SIL vECU or HIL board.

SIL (two sub-modes, selected automatically):
  • QMP memsave (preferred): reads guest framebuffer directly from QEMU's RAM
    via a QMP ``memsave`` command.  Used for the IC vECU (backend_ram, no CRTC).
    Requires the QEMU QMP socket and framebuffer geometry/address.
  • HMP screendump (fallback): issues ``screendump`` over the QEMU HMP monitor.
    Used when a device has an emulated CRTC (ramfb, pl110, …).

HIL: SSHes into the board, reads /dev/fb0, and converts the raw framebuffer
     to PNG on the host.  Requires ``sshpass`` on the host PATH.

Saves to:
    <downloads_root>/<SIL|HIL>/<YYYY-MM-DD>/<HHMMSS_ffffff_<label>.png>

Environment knobs:
    OPENSDV_DOWNLOADS   override the downloads root          (default ~/Downloads/openSDV)
    OPENSDV_HIL         "1" → HIL mode
    OPENSDV_HIL_HOST    board IP/hostname                    (default 192.168.1.6)
    OPENSDV_HIL_PASS    board SSH password                   (default root)
    OPENSDV_HIL_FB      framebuffer device                   (default /dev/fb0)
    OPENSDV_QMP_SOCK    QEMU QMP socket (memsave preferred)  (auto-detected if unset)
    OPENSDV_MON_SOCK    QEMU HMP monitor socket (screendump) (auto-detected if unset)
    OPENSDV_FB_ADDR     guest RAM address of framebuffer     (default 0x47100000)
    OPENSDV_FB_WIDTH    framebuffer width in pixels          (default 1920)
    OPENSDV_FB_HEIGHT   framebuffer height in pixels         (default 720)
    OPENSDV_FB_FMT      pixel format: XRGB8888 or RGB24      (default XRGB8888)
"""
from __future__ import annotations

import os
import io
import socket
import struct
import subprocess
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# PNG encoder (stdlib-only, same approach as targets.ppm_to_png)
# ---------------------------------------------------------------------------

def _rgb24_to_png(pixels: bytes, width: int, height: int, stride: int) -> bytes:
    """Encode raw RGB24 framebuffer data to PNG bytes (no Pillow needed)."""
    row_bytes = width * 3
    raw_rows = []
    for y in range(height):
        row = pixels[y * stride: y * stride + row_bytes]
        raw_rows.append(b"\x00" + row)
    raw = b"".join(raw_rows)

    def chunk(tag: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(tag + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, level=1))
        + chunk(b"IEND", b"")
    )


def _ppm_to_png(ppm: bytes) -> bytes:
    """Convert P6 PPM bytes → PNG bytes (stdlib-only)."""
    parts = ppm.split(maxsplit=4)
    if parts[0] != b"P6":
        raise ValueError(f"expected P6 PPM, got {parts[0]}")
    width, height = int(parts[1]), int(parts[2])
    pixels = parts[4]
    return _rgb24_to_png(pixels, width, height, width * 3)


# ---------------------------------------------------------------------------
# QEMU HMP monitor helper
# ---------------------------------------------------------------------------

def _qemu_screendump(monitor_sock: Path) -> bytes:
    """Trigger screendump via QEMU HMP monitor and return PNG bytes."""
    with tempfile.NamedTemporaryFile(suffix=".ppm", delete=False) as f:
        ppm_path = f.name

    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(5)
        sock.connect(str(monitor_sock))

        def _read_prompt():
            buf = b""
            while not buf.rstrip().endswith(b"(qemu)"):
                buf += sock.recv(4096)
            return buf

        _read_prompt()
        sock.sendall(f"screendump {ppm_path}\n".encode())
        _read_prompt()
        sock.close()

        # Wait for QEMU to flush the file
        for _ in range(20):
            if Path(ppm_path).exists() and Path(ppm_path).stat().st_size > 0:
                break
            time.sleep(0.05)

        return _ppm_to_png(Path(ppm_path).read_bytes())
    finally:
        try:
            os.unlink(ppm_path)
        except OSError:
            pass


def _find_monitor_sock() -> Optional[Path]:
    """Auto-detect the QEMU HMP monitor socket from OPENSDV_RUNTIME."""
    runtime = os.environ.get("OPENSDV_RUNTIME", "")
    if runtime:
        for p in Path(runtime).rglob("monitor.sock"):
            return p
    for p in Path("/tmp").glob("opensdv-*/*/monitor.sock"):
        return p
    return None


# ---------------------------------------------------------------------------
# QEMU QMP memsave helper (IC vECU / backend_ram)
# ---------------------------------------------------------------------------

import json as _json


def _qemu_memsave(
    qmp_sock: Path,
    fb_addr: int,
    fb_width: int,
    fb_height: int,
    fb_fmt: str = "XRGB8888",
) -> bytes:
    """Dump guest framebuffer via QMP memsave and return PNG bytes.

    fb_fmt: "XRGB8888" (4 B/px, B/G/R/X LE) or "RGB24" (3 B/px, R/G/B).
    """
    bpp = 4 if fb_fmt == "XRGB8888" else 3
    fb_size = fb_width * fb_height * bpp

    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as f:
        raw_path = f.name

    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect(str(qmp_sock))

        def _recv_json():
            buf = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
                try:
                    return _json.loads(buf)
                except _json.JSONDecodeError:
                    pass
            return {}

        def _send(cmd, **args):
            req = _json.dumps({"execute": cmd, "arguments": args}).encode() + b"\n"
            s.sendall(req)

        _recv_json()                            # greeting
        _send("qmp_capabilities")
        _recv_json()                            # capabilities ack
        _send("memsave", val=fb_addr, size=fb_size, filename=raw_path)
        _recv_json()
        s.close()

        # Wait for the file to be fully written
        for _ in range(100):
            if Path(raw_path).exists() and Path(raw_path).stat().st_size >= fb_size:
                break
            time.sleep(0.05)

        raw = Path(raw_path).read_bytes()
        if len(raw) < fb_size:
            raise RuntimeError(
                f"memsave too short: got {len(raw)} B, expected {fb_size} B"
            )

        if fb_fmt == "XRGB8888":
            # XRGB8888 LE: byte order is B, G, R, X → extract R, G, B
            pixels = bytearray(fb_width * fb_height * 3)
            for i in range(fb_width * fb_height):
                b, g, r = raw[i * 4], raw[i * 4 + 1], raw[i * 4 + 2]
                pixels[i * 3], pixels[i * 3 + 1], pixels[i * 3 + 2] = r, g, b
            return _rgb24_to_png(bytes(pixels), fb_width, fb_height, fb_width * 3)
        else:
            return _rgb24_to_png(raw, fb_width, fb_height, fb_width * 3)
    finally:
        try:
            os.unlink(raw_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# HIL framebuffer capture via SSH
# ---------------------------------------------------------------------------

def _hil_screendump(host: str, password: str, fb_device: str) -> bytes:
    """Read /dev/fb0 from the HIL board via SSH → PNG bytes."""
    sys_path = f"/sys/class/graphics/{Path(fb_device).name}"
    info_cmd = (
        f"cat {sys_path}/virtual_size {sys_path}/bits_per_pixel {sys_path}/stride"
    )
    ssh_base = [
        "sshpass", "-p", password,
        "ssh",
        "-o", "StrictHostKeyChecking=no",
        "-o", f"ConnectTimeout=10",
        "-o", "KexAlgorithms=+diffie-hellman-group1-sha1",
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        f"root@{host}",
    ]

    # Read framebuffer geometry
    res = subprocess.run(ssh_base + [info_cmd], capture_output=True, timeout=15)
    lines = res.stdout.decode().strip().splitlines()
    if len(lines) < 3:
        raise RuntimeError(f"could not read fb geometry from {host}: {res.stderr.decode()}")
    w_str, h_str = lines[0].split(",")
    width, height = int(w_str), int(h_str)
    bpp = int(lines[1])
    stride = int(lines[2])

    # Read raw framebuffer
    byte_count = stride * height
    dd_cmd = f"dd if={fb_device} bs={stride} count={height} 2>/dev/null"
    res = subprocess.run(ssh_base + [dd_cmd], capture_output=True, timeout=30)
    raw = res.stdout
    if len(raw) < byte_count // 2:
        raise RuntimeError(
            f"framebuffer read too short: got {len(raw)} B, expected {byte_count} B"
        )
    # Pad to expected size in case of short read
    if len(raw) < byte_count:
        raw = raw + b"\x00" * (byte_count - len(raw))

    if bpp == 32:
        # BGRA → RGB24
        pixels_rgb = bytearray(width * height * 3)
        for y in range(height):
            for x in range(width):
                i = y * stride + x * 4
                b, g, r = raw[i], raw[i + 1], raw[i + 2]
                j = (y * width + x) * 3
                pixels_rgb[j], pixels_rgb[j + 1], pixels_rgb[j + 2] = r, g, b
        return _rgb24_to_png(bytes(pixels_rgb), width, height, width * 3)
    else:
        # RGB24
        return _rgb24_to_png(raw, width, height, stride)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class FrameGrabber:
    """Screenshot capture for SIL (QEMU vECU) and HIL (Sabre Lite) test benches.

    SIL sub-modes (auto-selected):
      - QMP memsave: set ``qmp_sock`` (+ fb_addr/fb_width/fb_height).
        Used for IC vECU (backend_ram, no CRTC — screendump unavailable).
      - HMP screendump: set ``monitor_sock``.
        Used for openhmi demo (versatilepb/pl110, ramfb targets).

    Usage in a test::

        def test_speed_display(framegrab):
            path = framegrab.grab("speed_100")
            assert path.exists()

    Or standalone::

        g = FrameGrabber.from_env()
        path = g.grab("my_label")
    """

    # IC vECU defaults (backend_ram, arm virt, virt.ld _fb_base)
    IC_FB_ADDR   = 0x47100000
    IC_FB_WIDTH  = 1920
    IC_FB_HEIGHT = 720
    IC_FB_FMT    = "XRGB8888"

    def __init__(
        self,
        mode: str = "SIL",
        *,
        qmp_sock: Optional[Path] = None,
        monitor_sock: Optional[Path] = None,
        fb_addr: int = IC_FB_ADDR,
        fb_width: int = IC_FB_WIDTH,
        fb_height: int = IC_FB_HEIGHT,
        fb_fmt: str = IC_FB_FMT,
        hil_host: str = "192.168.1.6",
        hil_password: str = "root",
        hil_fb: str = "/dev/fb0",
        downloads_root: Optional[Path] = None,
    ):
        if mode not in ("SIL", "HIL"):
            raise ValueError(f"mode must be 'SIL' or 'HIL', got {mode!r}")
        self.mode = mode
        self._qmp_sock = Path(qmp_sock) if qmp_sock else None
        self._monitor_sock = Path(monitor_sock) if monitor_sock else None
        self._fb_addr = fb_addr
        self._fb_width = fb_width
        self._fb_height = fb_height
        self._fb_fmt = fb_fmt
        self._hil_host = hil_host
        self._hil_password = hil_password
        self._hil_fb = hil_fb
        self._downloads_root = Path(
            downloads_root
            or os.environ.get("OPENSDV_DOWNLOADS", Path.home() / "Downloads" / "openSDV")
        )

    @classmethod
    def from_env(cls) -> "FrameGrabber":
        mode = "HIL" if os.environ.get("OPENSDV_HIL", "0") == "1" else "SIL"
        return cls(
            mode=mode,
            qmp_sock=os.environ.get("OPENSDV_QMP_SOCK"),
            monitor_sock=os.environ.get("OPENSDV_MON_SOCK"),
            fb_addr=int(os.environ.get("OPENSDV_FB_ADDR", str(cls.IC_FB_ADDR)), 0),
            fb_width=int(os.environ.get("OPENSDV_FB_WIDTH", str(cls.IC_FB_WIDTH))),
            fb_height=int(os.environ.get("OPENSDV_FB_HEIGHT", str(cls.IC_FB_HEIGHT))),
            fb_fmt=os.environ.get("OPENSDV_FB_FMT", cls.IC_FB_FMT),
            hil_host=os.environ.get("OPENSDV_HIL_HOST", "192.168.1.6"),
            hil_password=os.environ.get("OPENSDV_HIL_PASS", "root"),
            hil_fb=os.environ.get("OPENSDV_HIL_FB", "/dev/fb0"),
        )

    def _capture_png(self) -> bytes:
        if self.mode == "SIL":
            # Prefer QMP memsave (backend_ram / IC vECU)
            qmp = self._qmp_sock or (
                Path(os.environ["OPENSDV_QMP_SOCK"])
                if os.environ.get("OPENSDV_QMP_SOCK") else None
            )
            if qmp:
                return _qemu_memsave(qmp, self._fb_addr, self._fb_width,
                                     self._fb_height, self._fb_fmt)
            # Fallback: HMP screendump (ramfb / pl110 targets)
            mon = self._monitor_sock or _find_monitor_sock()
            if mon is None:
                raise RuntimeError(
                    "no QEMU socket found; set OPENSDV_QMP_SOCK (memsave) or "
                    "OPENSDV_MON_SOCK (screendump), or start a vECU first"
                )
            return _qemu_screendump(Path(mon))
        else:
            return _hil_screendump(self._hil_host, self._hil_password, self._hil_fb)

    def _output_path(self, label: str) -> Path:
        now = datetime.now()
        date_dir = self._downloads_root / self.mode / now.strftime("%Y-%m-%d")
        date_dir.mkdir(parents=True, exist_ok=True)
        safe_label = "".join(c if c.isalnum() or c in "-_" else "_" for c in label)
        ts = now.strftime("%H%M%S_%f")
        filename = f"{ts}_{safe_label}.png" if safe_label else f"{ts}.png"
        return date_dir / filename

    def grab(self, label: str = "") -> Path:
        """Capture a screenshot and save it.

        Returns the absolute path of the saved PNG file.
        """
        png = self._capture_png()
        path = self._output_path(label)
        path.write_bytes(png)
        return path
