"""QNX head unit (QNX/hu): portable core unit test, and an end-to-end run of the real app binary against the real
HVAC hub. Only the display and the mouse are replaced (a script of pointer events, frames dumped to a PPM);
the sockets, protocol, layout and button logic are the code that runs on the Raspberry Pi.
"""
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HU = ROOT / "QNX/hu"
sys.path.insert(0, str(ROOT / "tools"))
from hvac_hub import EV_CC_CMD, HvacHub, build_event  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("make") or not Path("/usr/bin/gcc").exists(), reason="needs make and gcc")
ENV = {"PATH": "/usr/bin:/bin"}


@pytest.fixture(scope="module")
def built():
    for target in ("hu_core_test", "host"):
        r = subprocess.run(["make", "-C", str(HU), target], capture_output=True, text=True, env=ENV)
        assert r.returncode == 0, r.stdout + r.stderr
    return HU


def test_core_unit_test_passes(built):
    r = subprocess.run([str(built / "hu_core_test")], capture_output=True, text=True)
    assert r.returncode == 0 and "all checks passed" in r.stdout, r.stdout


def test_encoder_is_byte_identical_to_the_hubs(built):
    r = subprocess.run([str(built / "hu_core_test"), "--dump"], capture_output=True, text=True)
    assert r.stdout.strip() == build_event(EV_CC_CMD, 4, 0x0102).hex()


def _click(t_ms, x, y):
    return [f"{t_ms} {x} {y} 1", f"{t_ms + 60} {x} {y} 0"]


def _free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close()
    return p


def run_hu(tmp_path, hub, hu_port, clicks, total_ms=3500, size=(1280, 720)):
    script = tmp_path / "clicks.txt"
    script.write_text("\n".join(clicks + [f"{total_ms} quit"]) + "\n")
    dump = tmp_path / "frame.ppm"
    env = {**ENV, "HU_HOST_SCRIPT": str(script), "HU_HOST_DUMP": str(dump),
           "HU_HOST_W": str(size[0]), "HU_HOST_H": str(size[1])}
    r = subprocess.run([str(HU / "qnx_hu_host"), "--hub", "127.0.0.1", "--hub-port", str(hub.rx.getsockname()[1]),
                        "--listen-port", str(hu_port), "--group", "127.0.0.1"],
                       capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    return dump, r.stderr


def ppm_pixels(path):
    data = path.read_bytes()
    head, rest = data.split(b"\n255\n", 1)
    w, h = map(int, head.split(b"\n")[1].split())
    return w, h, rest


def has_colour(path, rgb, minimum=200):
    w, h, px = ppm_pixels(path)
    return px.count(bytes(rgb)) // 3 >= minimum if False else sum(1 for i in range(0, len(px), 3) if px[i:i + 3] == bytes(rgb)) >= minimum


def test_mouse_clicks_drive_the_hub_and_the_screen_shows_the_hubs_answer(built, tmp_path):
    hu_port = _free_udp_port()
    hub = HvacHub(group=None, port=0, bind="127.0.0.1", sinks=[("127.0.0.1", hu_port)])
    hub.start()
    hub.vehicle_kmh = 60.0
    try:
        clicks = (_click(800, 530, 270)        # TEMP +     (22 -> 23)
                  + _click(1200, 330, 432)     # AC toggle  (off -> on)
                  + _click(1600, 538, 576)     # FAN +      (0 -> 1)
                  + _click(2000, 824, 604)     # CC SET     (captures 60 km/h)
                  + _click(2400, 1170, 604))   # CC +5      (60 -> 65)
        dump, err = run_hu(tmp_path, hub, hu_port, clicks)
        s = hub.snapshot()
        assert (s["temp"], s["ac"], s["fan"], s["cc_state"], s["cc_set"]) == (23, 1, 1, 1, 65), (s, err)
        assert s["source"] == "head-unit"
        assert has_colour(dump, (0x2D, 0xD4, 0xA7)), "the cruise ACTIVE chip (green) is on screen"
    finally:
        hub.close()


def test_a_press_that_is_released_elsewhere_sends_nothing(built, tmp_path):
    hu_port = _free_udp_port()
    hub = HvacHub(group=None, port=0, bind="127.0.0.1", sinks=[("127.0.0.1", hu_port)])
    hub.start()
    try:
        clicks = ["800 530 270 1", "860 100 100 1", "900 100 100 0"]   # press on TEMP +, drag away, release
        run_hu(tmp_path, hub, hu_port, clicks, total_ms=1800)
        assert hub.snapshot()["temp"] == 22 and hub.snapshot()["rev"] == 0
    finally:
        hub.close()


def test_the_display_starts_populated_because_the_hub_answers_sync(built, tmp_path):
    hu_port = _free_udp_port()
    hub = HvacHub(group=None, port=0, bind="127.0.0.1", sinks=[("127.0.0.1", hu_port)])
    hub.start()
    hub.set_from_panel(temp=18, ac=True, fan=3)                          # state exists before the head unit starts
    try:
        dump, err = run_hu(tmp_path, hub, hu_port, [], total_ms=1500)
        assert hub.snapshot()["temp"] == 18                              # looking is not changing
        assert has_colour(dump, (0x2D, 0xD4, 0xA7), 1000), "A/C switch is drawn in its ON colour"
    finally:
        hub.close()


def test_layout_renders_at_other_resolutions(built, tmp_path):
    hu_port = _free_udp_port()
    hub = HvacHub(group=None, port=0, bind="127.0.0.1", sinks=[("127.0.0.1", hu_port)])
    hub.start()
    try:
        for size in ((1920, 1080), (800, 480)):
            dump, _ = run_hu(tmp_path, hub, hu_port, [], total_ms=900, size=size)
            assert ppm_pixels(dump)[:2] == size
    finally:
        hub.close()
