"""Phase 11.3 acceptance (digital I/O) on a Renode MCU vECU: a stimulus driven on input PA0 is copied by the
firmware to output PA5, and both are visible through the platform API."""
from pathlib import Path

import pytest

from opensdv.config import find_renode
from opensdv.web.api_platform import manager

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "stm32f4_dio" / "stm32f4_dio.elf"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")


@requires_renode
def test_input_pin_is_copied_to_output_pin():
    import time
    binary = manager.store.add("stm32f4_dio.elf", SAMPLE.read_bytes())
    ecu = manager.create("DIO_MCU", "MCU", binary["id"], {"board": "platforms/boards/stm32f4_discovery-kit.repl"})
    manager.start(ecu.id)
    try:
        time.sleep(2)
        manager.set_time(ecu.id, "paused")
        def out_bit():
            regs = manager.dio_state(ecu.id)["A"]
            return (int(regs["output"], 16) >> 5) & 1
        def copied_within(expected, timeout=5.0):
            """Run freely until the output matches, then pause. Polls, so host load cannot fail it early."""
            manager.set_time(ecu.id, "free")
            end = time.time() + timeout
            try:
                while time.time() < end:
                    if out_bit() == expected:
                        return True
                    time.sleep(0.05)
                return False
            finally:
                manager.set_time(ecu.id, "paused")

        manager.drive_input(ecu.id, "A", 0, 1)
        assert copied_within(1)
        manager.drive_input(ecu.id, "A", 0, 0)
        assert copied_within(0)
    finally:
        manager.stop(ecu.id)
