"""opensdv/openhmi/audio.c: the PL041/AACI bare-metal audio driver. Verified against QEMU's own
emulated PL041+LM4549 codec (hw/audio/pl041.c, lm4549.c) by building a tiny ARM test binary,
booting it under QEMU versatilepb with a `-audio driver=wav` backend (headless, no real
speakers), and FFT-checking the captured WAV for the exact tones the binary was told to play.

Skipped unless arm-none-eabi-gcc and qemu-system-arm are both present.
"""
import os
import shutil
import subprocess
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


def _dominant_freq(segment, rate):
    seg = segment - segment.mean()
    if np.abs(seg).max() < 10:
        return 0.0
    spec = np.abs(np.fft.rfft(seg))
    freqs = np.fft.rfftfreq(len(seg), d=1.0 / rate)
    return freqs[np.argmax(spec[1:]) + 1]


@requires_arm_qemu
def test_audio_tone_driver_produces_real_tones(tmp_path):
    elf = tmp_path / "audio_tone_test.elf"
    build = subprocess.run(
        ["arm-none-eabi-gcc", "-mcpu=arm926ej-s", "-marm", "-O2",
         "-ffreestanding", "-nostartfiles", "-Wall", "-Wextra", "-Wno-unused-parameter",
         "-DUART0_BASE=0x101F1000UL",  # versatilepb PL011 UART0 (default in uart.c is arm virt)
         "-I", OPENHMI_DIR, "-I", IC_DISPLAY_DIR,
         os.path.join(IC_DISPLAY_DIR, "startup_versatilepb.s"),
         os.path.join(IC_DISPLAY_DIR, "uart.c"),
         os.path.join(OPENHMI_DIR, "tests", "audio_tone_test.c"),
         os.path.join(OPENHMI_DIR, "audio.c"),
         "-T", os.path.join(IC_DISPLAY_DIR, "versatilepb.ld"),
         "--specs=nano.specs", "--specs=nosys.specs", "-lm",
         "-Wl,--gc-sections", "-o", str(elf)],
        capture_output=True, text=True,
    )
    assert build.returncode == 0, f"build failed:\n{build.stderr}"

    sock_path = tmp_path / "audio_uart.sock"
    wav_path = tmp_path / "out.wav"
    proc = subprocess.Popen(
        ["qemu-system-arm", "-M", "versatilepb", "-cpu", "arm926", "-m", "128",
         "-kernel", str(elf), "-nographic",
         "-serial", f"chardev:uart0",
         "-chardev", f"socket,id=uart0,path={sock_path},server=on,wait=off",
         "-audio", f"driver=wav,path={wav_path}", "-monitor", "none"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        import socket
        import time

        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and not sock_path.exists():
            time.sleep(0.1)
        assert sock_path.exists(), "QEMU UART socket never appeared"

        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect(str(sock_path))
        buf = b""
        start = time.monotonic()
        while time.monotonic() - start < 8 and b"audio test done" not in buf:
            try:
                chunk = s.recv(256)
            except socket.timeout:
                break
            if not chunk:
                break
            buf += chunk
        s.close()
        assert b"audio test done" in buf, f"vECU never finished: {buf!r}"
    finally:
        proc.terminate()
        proc.wait(timeout=5)

    assert wav_path.exists() and wav_path.stat().st_size > 0

    w = wave.open(str(wav_path), "rb")
    raw = w.readframes(w.getnframes())
    rate = w.getframerate()
    data = np.frombuffer(raw, dtype=np.int16).reshape(-1, w.getnchannels())
    left = data[:, 0].astype(float)

    seg_tone1 = left[int(0.05 * rate):int(0.45 * rate)]
    seg_silence = left[int(0.52 * rate):int(0.58 * rate)]
    seg_tone2 = left[int(0.65 * rate):int(0.85 * rate)]

    assert abs(_dominant_freq(seg_tone1, rate) - 440.0) < 20.0
    assert _dominant_freq(seg_silence, rate) == 0.0
    assert abs(_dominant_freq(seg_tone2, rate) - 880.0) < 40.0
