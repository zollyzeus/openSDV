"""Phase 5: the real CruiseControl Application-layer code + Phase 4 RTE stubs, unmodified, built
and run on QEMU's KIT_AURIX_TC277_TRB (AURIX TriCore TC277) — the exact board prompt.md names.

This board model has no UART (confirmed against the QEMU source and `info qtree`), so unlike the
ARM926 cc_vecu this is driven over GDB-RSP instead: writing/reading g_can_bus fields directly in
guest memory while the CPU runs free, via the same opensdv.targets.gdbrsp.GdbClient the platform
already uses elsewhere for QEMU/MCU stimulus.

Skipped unless qemu-system-tricore and the pre-built ELF are present.  The TriCore cross-compiler
is NOT required at test time — it is only needed to rebuild the ELF (build_cc_vecu_tricore.sh),
and the compiled ELF is committed to the repository so CI can run this test without the toolchain.
"""
import os
import shutil
import subprocess
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ELF = os.path.join(HERE, "cc_vecu_tricore.elf")

sys.path.insert(0, HERE)
from run_cc_vecu_tricore import CcVecuTricoreBridge  # noqa: E402

requires_tricore_env = pytest.mark.skipif(
    shutil.which("qemu-system-tricore") is None
    or not os.path.isfile(ELF),
    reason="needs qemu-system-tricore and a built cc_vecu_tricore.elf",
)


@pytest.fixture
def qemu_tricore():
    port = 12350
    proc = subprocess.Popen(
        ["qemu-system-tricore", "-M", "KIT_AURIX_TC277_TRB", "-nographic",
         "-kernel", ELF, "-gdb", f"tcp::{port}", "-S", "-monitor", "none"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(1.0)
        yield port
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@requires_tricore_env
def test_real_cruise_control_state_machine_on_tricore(qemu_tricore):
    bridge = CcVecuTricoreBridge(ELF, gdb_port=qemu_tricore)
    try:
        bridge.connect()
        assert bridge._offsets["vehicle_speed"] == 0
        assert bridge._offsets["cc_active"] == 3

        # SET at 80 km/h -> CC must go ACTIVE with the requested set speed.
        bridge.write_field("vehicle_speed", 800)
        bridge.write_field("brake_pedal", 0)
        bridge.write_field("hmi_command", 1)   # CC_HMI_SET
        bridge.write_field("hmi_set_speed", 80)
        bridge.write_field("actual_speed", 790)
        t_before = bridge.tick_count()
        bridge.run_for(0.3)
        t_after = bridge.tick_count()
        state = bridge.read_all()

        assert t_after > t_before, "the real TriCore binary never ticked"
        assert state["cc_active"] == 1
        assert state["cc_state"] == 1  # CC_STATE_ACTIVE
        assert state["cc_set_speed"] == 80

        # Brake -> CC must go OVERRIDE (cc_active drops, state becomes OVERRIDE).
        bridge.write_field("hmi_command", 0)   # NOP, don't re-trigger the SET edge
        bridge.write_field("brake_pedal", 1)
        bridge.run_for(0.3)
        state = bridge.read_all()
        assert state["cc_active"] == 0
        assert state["cc_state"] == 2  # CC_STATE_OVERRIDE
    finally:
        bridge.close()
