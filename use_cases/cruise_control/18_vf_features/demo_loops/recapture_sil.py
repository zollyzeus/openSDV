#!/usr/bin/env python3
"""
recapture_sil.py — headless SIL screenshot capture for the IC cluster display.

Launches ic_display.elf in a headless QEMU (arm virt, display none), feeds
UART signals for each canonical capture state, dumps the framebuffer via QMP
memsave, and writes PNG files to the captures/ directory.

Usage:
    cd <repo-root>
    python3 use_cases/cruise_control/18_vf_features/demo_loops/recapture_sil.py
"""
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

HERE    = Path(__file__).parent
IC_ELF  = HERE.parent.parent / "09_vecu" / "ic_display" / "ic_display.elf"
CAPDIR  = HERE / "captures"

# Framebuffer geometry — must match main.c FB_BASE and pyqt_cluster_layout.h
FB_ADDR   = 0x47100000
FB_WIDTH  = 1920
FB_HEIGHT = 720
FB_SIZE   = FB_WIDTH * FB_HEIGHT * 4   # XRGB8888: 4 bytes/pixel = 5,529,600 bytes

SETTLE_S  = 2.0   # seconds to allow the HMI to render after sending signals

# ── capture states ────────────────────────────────────────────────────────────
# Signal strings use the UART text protocol defined in tasks.c parse_line().
CAPTURES = [
    {
        "file": "sil_step1_idle.png",
        "desc": "1 — Idle baseline (speed=0, RPM=800)",
        "signals": "V:0 N:800 S:0 T:0 G:0 E:1 M:1 m:0 "
                   "e:212 y:3 x:22 z:2 J:24 Z:0 C:0 I:0 d:0 "
                   "O:42318 h:135 l:0",
    },
    {
        "file": "sil_step3_telltales.png",
        "desc": "3 — Expanded telltale pack all active",
        "signals": "V:65 N:1800 S:1 T:70 G:1 E:1 M:1 m:63 "
                   "e:212 y:3 x:22 z:2 J:24 Z:0 C:0 I:0 d:0 "
                   "O:42318 h:135",
    },
    {
        "file": "sil_step6_final.png",
        "desc": "6 — CC active, speed 95, RPM 3400, HVAC on, LKA active",
        "signals": "V:95 N:3400 S:2 T:100 G:1 E:1 M:1 m:0 "
                   "e:45 y:0 x:26 z:7 J:32 Z:3 C:50 I:180 d:350 "
                   "l:1 o:92 O:42318 h:247",
    },
    {
        "file": "sil_step9_pod_layout.png",
        "desc": "9 — Trip, maintenance, media visible",
        "signals": "V:85 N:2600 S:1 T:90 G:1 E:1 M:1 m:0 "
                   "e:45 y:0 x:26 z:7 J:32 Z:0 C:0 I:0 d:0 "
                   "l:0 a:42000 b:85 f:7.20 g:1764 s:4800 u:62 "
                   "p:1 v:42 t:7 O:42318 h:247",
    },
    {
        "file": "sil_step10_safety_prnd.png",
        "desc": "10 — Safety pack, PRND at P",
        "signals": "V:0 N:800 S:0 T:0 G:0 E:1 M:1 m:0 "
                   "e:212 y:3 x:22 z:2 J:24 Z:0 C:0 I:0 d:0 "
                   "l:0 n:4 O:42318 h:247",
    },
]


# ── QMP memsave ───────────────────────────────────────────────────────────────

def qmp_memsave(qmp_sock: Path, addr: int, size: int, out_path: str) -> bool:
    """Dump guest RAM via QMP memsave. Returns True on success."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(15)
        s.connect(str(qmp_sock))

        def recv_json():
            buf = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
                try:
                    return json.loads(buf)
                except json.JSONDecodeError:
                    pass
            return {}

        recv_json()                     # QMP greeting
        s.sendall(b'{"execute":"qmp_capabilities"}\n')
        recv_json()                     # capabilities ack
        cmd = json.dumps({
            "execute": "memsave",
            "arguments": {"val": addr, "size": size, "filename": out_path},
        }).encode() + b"\n"
        s.sendall(cmd)
        reply = recv_json()
        return reply.get("return") is not None or "error" not in reply


def grab_png(qmp_sock: Path) -> bytes:
    """Dump FB via QMP memsave and return PNG bytes."""
    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as f:
        raw_path = f.name
    try:
        ok = qmp_memsave(qmp_sock, FB_ADDR, FB_SIZE, raw_path)
        if not ok:
            raise RuntimeError("QMP memsave returned error")

        # Wait for the file to be fully written
        for _ in range(60):
            if Path(raw_path).exists() and Path(raw_path).stat().st_size >= FB_SIZE:
                break
            time.sleep(0.1)

        raw = Path(raw_path).read_bytes()
        if len(raw) < FB_SIZE:
            raise RuntimeError(f"memsave too short: {len(raw)} < {FB_SIZE}")

        # XRGB8888 LE: bytes are B, G, R, X → convert to RGB
        img = Image.frombytes("RGBA", (FB_WIDTH, FB_HEIGHT), raw, "raw", "BGRA")
        img = img.convert("RGB")
        import io as _io
        buf = _io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    finally:
        try:
            os.unlink(raw_path)
        except OSError:
            pass


# ── UART helpers ──────────────────────────────────────────────────────────────

def uart_wait(sock_path: Path, timeout: float = 20.0):
    """Return a connected Unix-socket UART client."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if sock_path.exists():
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(5)
                s.connect(str(sock_path))
                return s
            except (FileNotFoundError, ConnectionRefusedError, OSError):
                pass
        time.sleep(0.2)
    raise TimeoutError(f"UART socket not ready: {sock_path}")


# ── QMP socket readiness ──────────────────────────────────────────────────────

def wait_qmp(sock_path: Path, timeout: float = 20.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if sock_path.exists():
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.settimeout(2)
                    s.connect(str(sock_path))
                    return True
            except (FileNotFoundError, ConnectionRefusedError, OSError):
                pass
        time.sleep(0.2)
    return False


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    if not IC_ELF.exists():
        sys.exit(f"ic_display.elf not found: {IC_ELF}\nRun build_ic_display.sh first.")

    CAPDIR.mkdir(exist_ok=True)

    uart_sock = Path(tempfile.mktemp(prefix="ic_uart_", suffix=".sock"))
    qmp_sock  = Path(tempfile.mktemp(prefix="ic_qmp_",  suffix=".sock"))
    log_path  = Path("/tmp/ic_cap_qemu.log")

    for p in (uart_sock, qmp_sock):
        if p.exists():
            p.unlink()

    print(f"Launching QEMU (headless, 128 MB) with {IC_ELF.name} …")
    cmd = [
        "qemu-system-arm",
        "-M", "virt,highmem=off", "-cpu", "cortex-a15", "-m", "128",
        "-kernel", str(IC_ELF),
        "-device", "ramfb",
        "-display", "none",
        "-serial", "chardev:uart0",
        "-chardev", f"socket,id=uart0,path={uart_sock},server=on,wait=off",
        "-qmp", f"unix:{qmp_sock},server=on,wait=off",
    ]
    log_f = open(log_path, "w")
    proc = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT)

    try:
        print(f"  Waiting for QMP socket …", end="", flush=True)
        if not wait_qmp(qmp_sock, timeout=20):
            sys.exit("\n  ERROR: QMP socket never appeared — check QEMU install")
        print(" ready")

        print(f"  Waiting for UART socket …", end="", flush=True)
        uart = uart_wait(uart_sock, timeout=20)
        print(" ready")

        # Allow firmware to boot and render the first idle frame
        print(f"  Booting (5.0 s) …", end="", flush=True)
        time.sleep(5.0)
        print(" done")

        for cap in CAPTURES:
            print(f"  Capturing: {cap['desc']}")
            uart.sendall((cap["signals"] + "\n").encode())
            time.sleep(SETTLE_S)

            try:
                png_bytes = grab_png(qmp_sock)
            except Exception as exc:
                print(f"    ERROR: {exc} — skipping {cap['file']}")
                continue

            out = CAPDIR / cap["file"]
            out.write_bytes(png_bytes)
            print(f"    → {out.name}  ({len(png_bytes) // 1024} KB)")

        uart.close()

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_f.close()
        for p in (uart_sock, qmp_sock):
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        print(f"QEMU stopped  (log: {log_path})")

    print("\nCaptures written to:", CAPDIR)
    for cap in CAPTURES:
        p = CAPDIR / cap["file"]
        if p.exists():
            print(f"  {p.name}  {p.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
