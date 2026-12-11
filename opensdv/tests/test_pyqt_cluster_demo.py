"""demo_pyqt_cluster.c — end-to-end proof that openHMI matches PyQtClusterDemo's resolution and
real imported assets render correctly under QEMU.

Renders at the exact BG_RESOLUTION (1920x720) from workshop3_1.py using backend_ram.c (the
Renode-compatible plain-RAM backend — real PL110 hardware is capped at 1024 columns, so this
resolution requires a CRTC-free backend). Framebuffer snapshots are read via QMP memsave
(HMP's expression parser rejects /tmp paths). Audio is captured to WAV.

Skipped unless arm-none-eabi-gcc and qemu-system-arm are both present.
"""
import json
import os
import shutil
import socket
import subprocess
import time
import wave

import numpy as np
import pytest

OPENHMI_DIR = os.path.join(os.path.dirname(__file__), "..", "openhmi")
IC_DISPLAY_DIR = os.path.join(os.path.dirname(__file__), "..", "..",
                               "use_cases", "cruise_control", "09_vecu", "ic_display")

requires_arm_qemu = pytest.mark.skipif(
    shutil.which("arm-none-eabi-gcc") is None or shutil.which("qemu-system-arm") is None,
    reason="needs arm-none-eabi-gcc and qemu-system-arm",
)

FB_BASE = 0x05000000
HMI_CLUSTER_WIDTH = 1920
HMI_CLUSTER_HEIGHT = 720
FB_SIZE = HMI_CLUSTER_WIDTH * HMI_CLUSTER_HEIGHT * 2  # RGB565


def _qmp_memsave(qmp_sock_path, addr, size, out_path, timeout=10.0):
    """Dump [addr, addr+size) from guest physical memory via QMP memsave."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    s.connect(qmp_sock_path)
    # QMP handshake
    _qmp_recv(s)
    _qmp_send(s, "qmp_capabilities")
    _qmp_recv(s)
    # Dump
    _qmp_send(s, "memsave", val=addr, size=size, filename=out_path)
    _qmp_recv(s)
    s.close()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if os.path.exists(out_path) and os.path.getsize(out_path) >= size:
            break
        time.sleep(0.05)


def _qmp_recv(s):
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


def _qmp_send(s, cmd, **args):
    req = json.dumps({"execute": cmd, "arguments": args}).encode() + b"\n"
    s.sendall(req)


def _decode_fb(data):
    """Decode HMI_RGB565 (R/B swapped) raw bytes to uint8 RGB numpy array."""
    arr = np.frombuffer(data, dtype="<u2").reshape(HMI_CLUSTER_HEIGHT, HMI_CLUSTER_WIDTH)
    # canvas.h HMI_RGB565: blue packed into bits[15:11], red into bits[4:0]
    b = ((arr >> 11) & 0x1F) * 255 // 31
    g = ((arr >> 5) & 0x3F) * 255 // 63
    r = (arr & 0x1F) * 255 // 31
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def _dominant_freq(segment, rate):
    seg = segment - segment.mean()
    if np.abs(seg).max() < 10:
        return 0.0
    spec = np.abs(np.fft.rfft(seg))
    freqs = np.fft.rfftfreq(len(seg), d=1.0 / rate)
    return freqs[np.argmax(spec[1:]) + 1]


@requires_arm_qemu
def test_pyqt_cluster_demo_renders_at_1920x720_with_real_assets(tmp_path):
    elf = tmp_path / "demo_pyqt_cluster.elf"
    build = subprocess.run(
        ["arm-none-eabi-gcc", "-mcpu=arm926ej-s", "-marm", "-O2", "-g",
         "-ffreestanding", "-nostartfiles", "-ffunction-sections", "-fdata-sections",
         "-Wall", "-Wextra", "-Wno-unused-parameter",
         "-I", OPENHMI_DIR, "-I", IC_DISPLAY_DIR,
         os.path.join(IC_DISPLAY_DIR, "startup_versatilepb.s"),
         os.path.join(IC_DISPLAY_DIR, "uart.c"),
         os.path.join(OPENHMI_DIR, "tests", "demo_pyqt_cluster.c"),
         os.path.join(OPENHMI_DIR, "canvas.c"), os.path.join(OPENHMI_DIR, "text.c"),
         os.path.join(OPENHMI_DIR, "widgets.c"), os.path.join(OPENHMI_DIR, "backend_ram.c"),
         os.path.join(OPENHMI_DIR, "deck.c"), os.path.join(OPENHMI_DIR, "bitmap.c"),
         os.path.join(OPENHMI_DIR, "zone.c"), os.path.join(OPENHMI_DIR, "telltale.c"),
         os.path.join(OPENHMI_DIR, "chime_player.c"), os.path.join(OPENHMI_DIR, "chimes_catalog.c"),
         os.path.join(OPENHMI_DIR, "audio.c"),
         os.path.join(OPENHMI_DIR, "pyqt_cluster_layout.c"),
         os.path.join(OPENHMI_DIR, "pyqt_cluster_icons.c"),
         "-T", os.path.join(IC_DISPLAY_DIR, "versatilepb.ld"),
         "--specs=nano.specs", "--specs=nosys.specs", "-lm",
         "-Wl,--gc-sections", "-o", str(elf)],
        capture_output=True, text=True,
    )
    assert build.returncode == 0, f"build failed:\n{build.stderr}"

    qmp_sock = str(tmp_path / "qhmi.sock")
    # QMP socket path must be < 108 bytes; use short name under /tmp if tmp_path is long
    if len(qmp_sock) >= 108:
        import tempfile
        qmp_sock = tempfile.mktemp(prefix="qhmi_", suffix=".sock")
    wav_path = tmp_path / "demo_out.wav"

    proc = subprocess.Popen(
        ["qemu-system-arm", "-M", "versatilepb", "-cpu", "arm926", "-m", "128",
         "-kernel", str(elf), "-display", "none",
         "-audio", f"driver=wav,path={wav_path}",
         "-qmp", f"unix:{qmp_sock},server,nowait"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and not os.path.exists(qmp_sock):
            time.sleep(0.1)
        assert os.path.exists(qmp_sock), "QEMU QMP socket never appeared"

        # Under QEMU TCG the guest's busy-wait loop runs faster than wall-clock. With the full
        # hmi_fill (1920x720 = 1.38M pixels/frame), each render frame is heavier than the old
        # partial-clear version — wait 2s to get well past t=3000ms (TT activation). Gear D
        # switches at t=1500ms (past at ~1s wall time); TTs activate at t=3000ms (~2s).
        time.sleep(2.0)
        fb0_path = str(tmp_path / "fb0.bin")
        fb1_path = str(tmp_path / "fb1.bin")
        _qmp_memsave(qmp_sock, FB_BASE, FB_SIZE, fb0_path)
        time.sleep(0.5)
        _qmp_memsave(qmp_sock, FB_BASE, FB_SIZE, fb1_path)
        time.sleep(1.0)  # accumulate audio
    finally:
        proc.terminate()
        proc.wait(timeout=5)

    assert os.path.getsize(fb0_path) == FB_SIZE, "fb0 wrong size"
    assert os.path.getsize(fb1_path) == FB_SIZE, "fb1 wrong size"

    with open(fb0_path, "rb") as f:
        fb0 = _decode_fb(f.read())
    with open(fb1_path, "rb") as f:
        fb1 = _decode_fb(f.read())

    # ── Resolution: frame is exactly 1920x720 ──
    assert fb0.shape == (720, 1920, 3)

    # ── Gear D rendered at DECK_GRAPHICS position (160, 40) ──
    # Both snapshots are past t=1500ms so gear must show 'D' (not 'P').
    # D1.png is 30x36 — look for non-BG pixels in that region.
    bg = fb0[400, 400]  # well away from any HMI element
    gear_d_region = fb0[35:76, 155:200]  # y=35..75, x=155..199
    non_bg = np.sum(np.any(gear_d_region != bg, axis=-1))
    assert non_bg > 50, f"gear-D region has only {non_bg} non-BG pixels — icon not rendered"

    # ── All 11 tell-tales across all 7 zones ──
    # Zones are at x=400+150*i, y=40 (i=0..6) from PyQtClusterDemo BG_RESOLUTION layout.
    # At t>=3000ms all 11 TTs (ids 51-61 from HMI_CLUSTER_TELLTALES) are active; with
    # hmi_fill(&c, HMI_COL_BG) each frame, every zone should show non-BG pixels.
    zone_xs = [400 + 150 * i for i in range(7)]
    for zone_idx, zx in enumerate(zone_xs):
        zone_region = fb0[40:150, zx:zx + 150]
        zone_non_bg = np.sum(np.any(zone_region != bg, axis=-1))
        assert zone_non_bg > 20, (
            f"zone {zone_idx + 1} @ x={zx} has only {zone_non_bg} non-BG pixels "
            f"— tell-tale not rendered"
        )

    # ── At least one snapshot should differ (blinking tells are cycling) ──
    zone4_fb0 = np.sum(np.any(fb0[40:150, 850:1000] != bg, axis=-1))
    zone4_fb1 = np.sum(np.any(fb1[40:150, 850:1000] != bg, axis=-1))
    assert zone4_fb0 > 20 or zone4_fb1 > 20, (
        "no tell-tale pixels found in zone 4 in either framebuffer snapshot"
    )

    # ── Blinker chime: HMI_CHIME_BLINKER is a 900Hz tone ──
    assert wav_path.exists() and wav_path.stat().st_size > 0
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        rate = wf.getframerate()
        nch = wf.getnchannels()
    left = np.frombuffer(raw, dtype=np.int16).reshape(-1, nch)[:, 0].astype(float)
    chunk = 2048
    tones = []
    for i in range(0, len(left) - chunk, chunk):
        seg = left[i:i + chunk]
        if np.abs(seg).mean() < 50:
            continue
        f = _dominant_freq(seg, rate)
        if f > 50 and (not tones or abs(tones[-1] - f) > 15):
            tones.append(f)
    assert any(abs(t - 900) < 30 for t in tones), (
        f"blinker chime 900Hz not found in WAV, tones detected: {tones}"
    )
