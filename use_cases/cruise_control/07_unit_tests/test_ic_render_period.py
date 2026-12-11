"""SW-IC-011: the IC renders at 20 Hz (50 ms) on both the QEMU SIL and the /dev/fb0 HIL target.

This is a source-consistency check, not a timing measurement: the three places that define the period
(the SIL OS alarm, the HIL loop and the render task's own clock) must all say 50 ms and must agree.
Measured cadence on the real targets is covered by the capture timestamps in 18_vf_features/demo_loops.
"""
import re
from pathlib import Path

IC = Path(__file__).resolve().parents[1] / "09_vecu/ic_display"
TARGET_HZ = 20
PERIOD_MS = 1000 // TARGET_HZ


def _text(name):
    return (IC / name).read_text(errors="ignore")


def test_sil_render_alarm_is_50_ticks_of_1ms():
    main = _text("main.c")
    m = re.search(r"Os_AddAlarm\(t_render,\s*(\d+)\)", main)
    assert m and int(m.group(1)) == PERIOD_MS
    assert "1 tick" in main and "1 ms" in main, "the tick length is documented as 1 ms"


def test_hil_render_interval_is_50ms():
    m = re.search(r"next_render\s*=\s*t\s*\+\s*(\d+)", _text("main_hil.c"))
    assert m and int(m.group(1)) == PERIOD_MS


def test_render_task_clock_advances_by_the_same_period():
    m = re.search(r"s_now_ms\s*\+=\s*(\d+)", _text("tasks.c"))
    assert m and int(m.group(1)) == PERIOD_MS


def test_all_three_definitions_agree():
    vals = {int(re.search(p, _text(f)).group(1)) for f, p in [
        ("main.c", r"Os_AddAlarm\(t_render,\s*(\d+)\)"),
        ("main_hil.c", r"next_render\s*=\s*t\s*\+\s*(\d+)"),
        ("tasks.c", r"s_now_ms\s*\+=\s*(\d+)")]}
    assert vals == {PERIOD_MS}
