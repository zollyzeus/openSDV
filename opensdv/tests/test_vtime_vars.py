"""Phase 11.1 and 11.2 acceptance on a Renode MCU vECU: virtual time is paused, stepped and run at a
speed factor; named ECU variables are read, written and read back; the counter is frozen while paused."""
import time

import pytest

from opensdv.config import find_renode
from opensdv.web.app import create_app
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "stm32f4_hello" / "stm32f4_hello.elf"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")


@pytest.fixture
def started_mcu():
    from opensdv.web.api_platform import manager
    binary = manager.store.add("stm32f4_hello.elf", SAMPLE.read_bytes())
    ecu = manager.create("TimeMCU", "MCU", binary["id"])
    manager.start(ecu.id)
    deadline = time.time() + 20
    while time.time() < deadline and "OPENSDV_VECU_BOOT_OK" not in "\n".join(l["text"] for l in ecu.uart.tail(50)):
        time.sleep(0.2)
    yield ecu
    manager.stop(ecu.id)


@requires_renode
def test_paused_clock_steps_exactly_and_counter_only_moves_when_running(started_mcu):
    from opensdv.web.api_platform import manager
    manager.set_time(started_mcu.id, "paused")
    t0 = manager.time_state(started_mcu.id)["virtual_time_s"]
    a = manager.read_variable(started_mcu.id, "tick_count")["value"]
    time.sleep(0.5)
    assert manager.read_variable(started_mcu.id, "tick_count")["value"] == a  # frozen while paused
    manager.step_time(started_mcu.id, 0.5)
    t1 = manager.time_state(started_mcu.id)["virtual_time_s"]
    assert abs((t1 - t0) - 0.5) < 0.05
    b = manager.read_variable(started_mcu.id, "tick_count")["value"]
    assert b != a                                   # the firmware ran during the step


@requires_renode
def test_variable_write_is_read_back_by_the_firmware(started_mcu):
    from opensdv.web.api_platform import manager
    manager.set_time(started_mcu.id, "paused")
    result = manager.write_variable(started_mcu.id, "opensdv_setpoint", "u32", 10)
    assert result["value"] == 10
    before = manager.read_variable(started_mcu.id, "tick_count")["value"]
    manager.step_time(started_mcu.id, 0.2)
    after = manager.read_variable(started_mcu.id, "tick_count")["value"]
    assert (after - before) % (2 ** 32) > 0 and (after - before) % 10 == 0  # increments are multiples of 10


@requires_renode
def test_speed_mode_moves_the_clock_and_reports_achieved_factor(started_mcu):
    from opensdv.web.api_platform import manager
    manager.set_time(started_mcu.id, "paused")
    t0 = manager.time_state(started_mcu.id)["virtual_time_s"]
    wall0 = time.time()
    manager.set_time(started_mcu.id, "speed", 4.0)
    time.sleep(1.0)
    state = manager.time_state(started_mcu.id)       # read while speed mode is still active
    manager.set_time(started_mcu.id, "paused")
    virtual = state["virtual_time_s"] - t0
    wall = time.time() - wall0
    assert virtual > 0.5 * wall                    # the clock moved while in speed mode
    assert state["factor"] == 4.0
    assert state["achieved_factor"] is None or state["achieved_factor"] > 0


@requires_renode
def test_unknown_variable_is_reported(started_mcu):
    client = create_app().test_client()
    r = client.get(f"/api/v1/vecu/{started_mcu.id}/vars/no_such_symbol")
    assert r.status_code == 404
    r = client.get(f"/api/v1/vecu/{started_mcu.id}/time")
    assert r.status_code == 200 and "virtual_time_s" in r.get_json()
