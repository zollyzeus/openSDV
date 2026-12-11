"""Virtual time on a QEMU MPU vECU: pause freezes the guest (its counter does not move, read through the
GDB stub), resume moves it again, and step and speed factors are refused because QEMU exposes no clock."""
import time
from pathlib import Path

import pytest

from opensdv.config import find_qemu

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "aarch64_virt_hello" / "aarch64_virt_hello.elf"
requires_qemu = pytest.mark.skipif(find_qemu("aarch64") is None, reason="qemu-system-aarch64 not installed")


@pytest.fixture
def started_mpu():
    from opensdv.web.api_platform import manager
    binary = manager.store.add("aarch64_virt_hello.elf", SAMPLE.read_bytes())
    ecu = manager.create("TimeMPU", "MPU", binary["id"])
    manager.start(ecu.id)
    time.sleep(2)
    yield ecu
    manager.stop(ecu.id)


@requires_qemu
def test_paused_mpu_guest_is_frozen_and_resumes(started_mpu):
    from opensdv.web.api_platform import manager
    assert manager.set_time(started_mpu.id, "paused")["mode"] == "paused"
    assert manager.time_state(started_mpu.id)["mode"] == "paused"
    a = manager.read_variable(started_mpu.id, "tick_count")["value"]
    time.sleep(0.5)
    assert manager.read_variable(started_mpu.id, "tick_count")["value"] == a   # frozen while paused

    assert manager.set_time(started_mpu.id, "free")["mode"] == "free"
    time.sleep(0.3)
    b = manager.read_variable(started_mpu.id, "tick_count")["value"]
    assert (b - a) % 2 ** 32 > 0                                              # the guest runs again


@requires_qemu
def test_mpu_refuses_step_and_speed_factor_with_the_reason(started_mpu):
    from opensdv.web.api_platform import manager
    manager.set_time(started_mpu.id, "paused")
    with pytest.raises(RuntimeError, match="icount_shift"):
        manager.step_time(started_mpu.id, 0.5)
    with pytest.raises(ValueError, match="icount_shift"):
        manager.set_time(started_mpu.id, "speed", 4.0)
    assert manager.time_state(started_mpu.id)["mode"] == "paused"            # refusals change nothing
    manager.set_time(started_mpu.id, "free")
