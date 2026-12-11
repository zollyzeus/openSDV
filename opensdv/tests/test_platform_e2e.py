"""Phase 3 acceptance: boot an MCU vECU (Renode) and an MPU vECU (QEMU) from uploaded binaries,
read their UART output through the REST API, and capture an MPU display frame."""
import shutil
import time
from pathlib import Path

import pytest

from opensdv.config import find_renode, find_qemu
from opensdv.targets.binaries import BinaryStore

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
requires_qemu = pytest.mark.skipif(find_qemu("aarch64") is None, reason="qemu-system-aarch64 not installed")


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _upload(client, path):
    with open(path, "rb") as f:
        r = client.post("/api/v1/binaries", data={"file": (f, path.name)}, content_type="multipart/form-data")
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def _uart_text(client, ecu_id):
    lines = client.get(f"/api/v1/vecu/{ecu_id}/uart?limit=300").get_json()["lines"]
    return "\n".join(l["text"] for l in lines)


def _wait_for(predicate, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.5)
    return False


@requires_renode
def test_mcu_vecu_boots_stm32_firmware_and_prints_uart(client):
    binary = _upload(client, SAMPLES / "stm32f4_hello" / "stm32f4_hello.elf")
    ecu = client.post("/api/v1/vecu", json={"name": "Engine_MCU", "platform": "MCU",
                                            "binary_id": binary["id"]}).get_json()
    try:
        r = client.post(f"/api/v1/vecu/{ecu['id']}/start")
        assert r.status_code == 200 and r.get_json()["state"] == "running"
        assert _wait_for(lambda: "OPENSDV_VECU_BOOT_OK" in _uart_text(client, ecu["id"]))
    finally:
        client.post(f"/api/v1/vecu/{ecu['id']}/stop")
    assert "Hello from STM32F4 virtual ECU" in _uart_text(client, ecu["id"])


@requires_qemu
def test_mpu_vecu_boots_aarch64_image_and_captures_display(client):
    binary = _upload(client, SAMPLES / "aarch64_virt_hello" / "aarch64_virt_hello.elf")
    ecu = client.post("/api/v1/vecu", json={"name": "Cockpit_MPU", "platform": "MPU",
                                            "binary_id": binary["id"]}).get_json()
    try:
        r = client.post(f"/api/v1/vecu/{ecu['id']}/start")
        assert r.status_code == 200 and r.get_json()["state"] == "running"
        assert _wait_for(lambda: "OPENSDV_MPU_BOOT_OK" in _uart_text(client, ecu["id"]))
        shot = client.get(f"/api/v1/vecu/{ecu['id']}/screen.png")
        assert shot.status_code == 200 and shot.data[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        client.post(f"/api/v1/vecu/{ecu['id']}/stop")


def test_binary_upload_rejects_garbage_hex(client):
    r = client.post("/api/v1/binaries", data={"file": (__import__("io").BytesIO(b":ZZ\n"), "bad.hex")},
                    content_type="multipart/form-data")
    assert r.status_code == 400 and "error" in r.get_json()


def _png_pixel(png, x, y):
    """Decode one RGB pixel from an 8-bit RGB PNG produced by the platform (no filters used)."""
    import struct
    import zlib
    pos, idat, width = 8, b"", 0
    while pos < len(png):
        length, tag = struct.unpack(">I4s", png[pos:pos + 8])
        body = png[pos + 8:pos + 8 + length]
        if tag == b"IHDR":
            width = struct.unpack(">I", body[:4])[0]
        if tag == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    row = 1 + width * 3
    off = y * row + 1 + x * 3
    return tuple(raw[off:off + 3])


@pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
def test_mcu_display_captures_lcd_framebuffer(client):
    """STM32F429 sample draws a red background with a white band; the capture must show it."""
    from opensdv.web.api_platform import manager
    binary = manager.store.add("stm32f429_lcd.elf",
                               (SAMPLES / "stm32f429_lcd" / "stm32f429_lcd.elf").read_bytes())
    ecu = manager.create("LCD_MCU", "MCU", binary["id"], {
        "board": "platforms/cpus/stm32f429.repl", "uart": "sysbus.usart1",
        "display": {"symbol": "opensdv_fb", "width": 160, "height": 96}})
    try:
        manager.start(ecu.id)
        assert _wait_for(lambda: "LCD frame drawn" in "\n".join(l["text"] for l in ecu.uart.tail(50)))
        time.sleep(0.5)
        shot = client.get(f"/api/v1/vecu/{ecu.id}/screen.png")
        assert shot.status_code == 200 and shot.data[:8] == b"\x89PNG\r\n\x1a\n"
        assert _png_pixel(shot.data, 80, 48) == (255, 255, 255)   # white band
        assert _png_pixel(shot.data, 80, 10) == (255, 0, 0)       # red background
        assert _png_pixel(shot.data, 0, 0) == (0, 255, 0)         # green border
    finally:
        manager.stop(ecu.id)


@pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
def test_mcu_display_renders_lvgl_sample(client):
    """LVGL 9.2 renders a dark background, a label and an arc into the LCD framebuffer."""
    from opensdv.web.api_platform import manager
    binary = manager.store.add("stm32f429_lvgl.elf",
                               (SAMPLES / "stm32f429_lvgl" / "stm32f429_lvgl.elf").read_bytes())
    ecu = manager.create("LVGL_MCU", "MCU", binary["id"], {
        "board": "platforms/cpus/stm32f429.repl", "uart": "sysbus.usart1",
        "display": {"symbol": "opensdv_fb", "width": 160, "height": 96}})
    try:
        manager.start(ecu.id)
        assert _wait_for(lambda: "LVGL frame rendered" in "\n".join(l["text"] for l in ecu.uart.tail(50)))
        time.sleep(0.5)
        shot = client.get(f"/api/v1/vecu/{ecu.id}/screen.png")
        assert shot.status_code == 200
        assert _png_pixel(shot.data, 5, 5) == (16, 32, 66)        # LVGL background 0x102040 after RGB565 quantisation
        arc_pixels = {_png_pixel(shot.data, x, y) for x in range(40, 120, 4) for y in range(20, 90, 4)}
        assert any(p[2] > 200 and p[0] < 100 for p in arc_pixels)  # blue arc drawn by LVGL
    finally:
        manager.stop(ecu.id)
