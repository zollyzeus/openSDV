"""Tests for opensdv.core.framegrab — FrameGrabber (SIL + HIL)."""
import os
import struct
import zlib
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from opensdv.core.framegrab import FrameGrabber, _rgb24_to_png, _ppm_to_png


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _make_ppm(width=4, height=2) -> bytes:
    header = f"P6\n{width} {height}\n255\n".encode()
    total = width * height * 3
    pixels = bytes([i % 256 for i in range(total)])
    return header + pixels


def _png_dimensions(png: bytes):
    # IHDR chunk starts at offset 16
    w = struct.unpack(">I", png[16:20])[0]
    h = struct.unpack(">I", png[20:24])[0]
    return w, h


def _valid_png(data: bytes) -> bool:
    return data[:8] == b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------------------
# PNG encoder unit tests
# ---------------------------------------------------------------------------

class TestRgb24ToPng:
    def test_produces_valid_png_signature(self):
        pixels = bytes(4 * 2 * 3)
        png = _rgb24_to_png(pixels, 4, 2, 4 * 3)
        assert _valid_png(png)

    def test_dimensions_embedded_in_ihdr(self):
        pixels = bytes(10 * 7 * 3)
        png = _rgb24_to_png(pixels, 10, 7, 10 * 3)
        assert _png_dimensions(png) == (10, 7)

    def test_stride_larger_than_width(self):
        # stride = width*3 + 4 padding bytes per row
        width, height = 4, 2
        stride = width * 3 + 4
        pixels = bytes(stride * height)
        png = _rgb24_to_png(pixels, width, height, stride)
        assert _valid_png(png)
        assert _png_dimensions(png) == (width, height)

    def test_32bpp_path_produces_png(self):
        # 32bpp BGRA data: 2×2
        raw = bytes([0, 128, 255, 0] * 4)  # B=0,G=128,R=255,A=0
        # _rgb24_to_png expects already-converted RGB24 — this is exercised via
        # the FrameGrabber._hil_screendump bpp==32 path; here just verify encoder
        pixels = bytes([255, 128, 0] * 4)  # R,G,B after BGRA→RGB
        png = _rgb24_to_png(pixels, 2, 2, 2 * 3)
        assert _valid_png(png)


class TestPpmToPng:
    def test_round_trip(self):
        ppm = _make_ppm(8, 6)
        png = _ppm_to_png(ppm)
        assert _valid_png(png)
        assert _png_dimensions(png) == (8, 6)

    def test_raises_on_bad_magic(self):
        with pytest.raises(ValueError, match="P6"):
            _ppm_to_png(b"P5\n1 1\n255\n\xff")


# ---------------------------------------------------------------------------
# FrameGrabber construction
# ---------------------------------------------------------------------------

class TestFrameGrabberConstruct:
    def test_from_env_defaults_to_sil(self, monkeypatch):
        monkeypatch.delenv("OPENSDV_HIL", raising=False)
        g = FrameGrabber.from_env()
        assert g.mode == "SIL"

    def test_from_env_hil_when_set(self, monkeypatch):
        monkeypatch.setenv("OPENSDV_HIL", "1")
        monkeypatch.setenv("OPENSDV_HIL_HOST", "10.0.0.5")
        g = FrameGrabber.from_env()
        assert g.mode == "HIL"
        assert g._hil_host == "10.0.0.5"

    def test_invalid_mode_raises(self):
        with pytest.raises(ValueError):
            FrameGrabber(mode="CLOUD")

    def test_downloads_root_from_env(self, monkeypatch, tmp_path):
        monkeypatch.setenv("OPENSDV_DOWNLOADS", str(tmp_path / "dl"))
        g = FrameGrabber.from_env()
        assert g._downloads_root == tmp_path / "dl"


# ---------------------------------------------------------------------------
# Output path structure
# ---------------------------------------------------------------------------

class TestOutputPath:
    def test_sil_path_structure(self, tmp_path):
        g = FrameGrabber(mode="SIL", downloads_root=tmp_path)
        path = g._output_path("speed_test")
        # tmp/<SIL>/<date>/<timestamp>_speed_test.png
        assert path.parent.parent == tmp_path / "SIL"
        assert path.suffix == ".png"
        assert "speed_test" in path.name

    def test_hil_path_structure(self, tmp_path):
        g = FrameGrabber(mode="HIL", downloads_root=tmp_path)
        path = g._output_path("cc_active")
        assert path.parent.parent == tmp_path / "HIL"
        assert "cc_active" in path.name

    def test_empty_label_omits_separator(self, tmp_path):
        g = FrameGrabber(mode="SIL", downloads_root=tmp_path)
        path = g._output_path("")
        assert "__" not in path.name  # no double underscore

    def test_unsafe_label_chars_sanitised(self, tmp_path):
        g = FrameGrabber(mode="SIL", downloads_root=tmp_path)
        path = g._output_path("test/step:1")
        assert "/" not in path.name
        assert ":" not in path.name

    def test_date_folder_matches_today(self, tmp_path):
        from datetime import date
        g = FrameGrabber(mode="SIL", downloads_root=tmp_path)
        path = g._output_path("x")
        assert path.parent.name == date.today().strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# SIL grab (mocked QEMU monitor)
# ---------------------------------------------------------------------------

class TestSilGrab:
    def _make_grabber(self, tmp_path, sock_path):
        return FrameGrabber(mode="SIL", monitor_sock=sock_path, downloads_root=tmp_path)

    def test_grab_calls_qemu_screendump_and_saves(self, tmp_path):
        fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50
        with patch("opensdv.core.framegrab._qemu_screendump", return_value=fake_png):
            g = FrameGrabber(mode="SIL", monitor_sock=tmp_path / "monitor.sock",
                             downloads_root=tmp_path)
            path = g.grab("unit_test")
        assert path.exists()
        assert path.read_bytes() == fake_png
        assert "unit_test" in path.name

    def test_grab_no_monitor_sock_raises(self, tmp_path):
        with patch("opensdv.core.framegrab._find_monitor_sock", return_value=None):
            g = FrameGrabber(mode="SIL", downloads_root=tmp_path)
            with pytest.raises(RuntimeError, match="QEMU socket"):
                g.grab()

    def test_grab_auto_detects_monitor_sock(self, tmp_path):
        fake_sock = tmp_path / "monitor.sock"
        fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 10
        with patch("opensdv.core.framegrab._find_monitor_sock", return_value=fake_sock), \
             patch("opensdv.core.framegrab._qemu_screendump", return_value=fake_png):
            g = FrameGrabber(mode="SIL", downloads_root=tmp_path)
            path = g.grab("auto")
        assert path.exists()


# ---------------------------------------------------------------------------
# HIL grab (mocked SSH)
# ---------------------------------------------------------------------------

class TestHilGrab:
    def test_grab_calls_hil_and_saves(self, tmp_path):
        ppm = _make_ppm(16, 8)
        fake_png = _ppm_to_png(ppm)
        with patch("opensdv.core.framegrab._hil_screendump", return_value=fake_png):
            g = FrameGrabber(mode="HIL", hil_host="192.168.1.6",
                             downloads_root=tmp_path)
            path = g.grab("hil_test")
        assert path.exists()
        assert "hil_test" in path.name
        assert path.parent.parent.name == "HIL"

    def test_hil_screendump_rgb24(self, tmp_path, monkeypatch):
        """_hil_screendump with 24bpp data produces valid PNG."""
        width, height, stride = 8, 4, 24
        pixels = bytes(range(stride * height))
        bpp = 24

        def fake_run(cmd, **kwargs):
            m = MagicMock()
            if "virtual_size" in " ".join(cmd):
                m.stdout = f"{width},{height}\n{bpp}\n{stride}\n".encode()
                m.stderr = b""
            else:
                m.stdout = pixels
                m.stderr = b""
            m.returncode = 0
            return m

        monkeypatch.setattr("subprocess.run", fake_run)
        from opensdv.core.framegrab import _hil_screendump
        png = _hil_screendump("192.168.1.6", "root", "/dev/fb0")
        assert _valid_png(png)
        assert _png_dimensions(png) == (width, height)

    def test_hil_screendump_bgra(self, tmp_path, monkeypatch):
        """_hil_screendump with 32bpp BGRA data converts to RGB24 PNG."""
        width, height, stride = 4, 2, 16  # 4 * 4 bytes
        bpp = 32
        pixels = bytes([0, 128, 255, 0] * width * height)  # BGRA

        def fake_run(cmd, **kwargs):
            m = MagicMock()
            if "virtual_size" in " ".join(cmd):
                m.stdout = f"{width},{height}\n{bpp}\n{stride}\n".encode()
                m.stderr = b""
            else:
                m.stdout = pixels
                m.stderr = b""
            m.returncode = 0
            return m

        monkeypatch.setattr("subprocess.run", fake_run)
        from opensdv.core.framegrab import _hil_screendump
        png = _hil_screendump("192.168.1.6", "root", "/dev/fb0")
        assert _valid_png(png)
        assert _png_dimensions(png) == (width, height)


# ---------------------------------------------------------------------------
# pytest fixture (integration)
# ---------------------------------------------------------------------------

class TestFramegrabFixture:
    def test_fixture_yields_grabber(self, framegrab):
        assert isinstance(framegrab, FrameGrabber)

    def test_fixture_sil_in_non_hil_session(self, monkeypatch, framegrab):
        # In the standard test session OPENSDV_HIL is not set, so mode=SIL
        if os.environ.get("OPENSDV_HIL") != "1":
            assert framegrab.mode == "SIL"


# ---------------------------------------------------------------------------
# HIL live grab (skipped unless OPENSDV_HIL=1 and board reachable)
# ---------------------------------------------------------------------------

@pytest.mark.hil
def test_hil_framegrab_live(tmp_path):
    """Live HIL grab: reads /dev/fb0 from 192.168.1.6 and saves a PNG."""
    g = FrameGrabber(
        mode="HIL",
        hil_host="192.168.1.6",
        hil_password="root",
        hil_fb="/dev/fb0",
        downloads_root=tmp_path,
    )
    path = g.grab("live_hil_test")
    assert path.exists(), f"PNG not saved: {path}"
    assert path.stat().st_size > 100, "PNG too small — capture likely failed"
    assert _valid_png(path.read_bytes()), "output is not a valid PNG"
    print(f"\nHIL screenshot saved → {path}")
