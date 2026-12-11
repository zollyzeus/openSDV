"""MPU (QEMU) variable access through the GDB stub, UDS ECU reset, and the FlexRay timing check."""
import os
import statistics
import time
from pathlib import Path

import pytest

from opensdv.config import find_qemu
from opensdv.core import can_io
from opensdv.protocols.schedules import FlexRayCluster
from opensdv.protocols.uds import UdsClient, UdsServer

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "aarch64_virt_hello" / "aarch64_virt_hello.elf"
requires_qemu = pytest.mark.skipif(find_qemu("aarch64") is None, reason="qemu-system-aarch64 not installed")
vcan0 = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


@requires_qemu
def test_mpu_variables_read_write_through_gdb_stub():
    from opensdv.web.api_platform import manager
    binary = manager.store.add("aarch64_virt_hello.elf", SAMPLE.read_bytes())
    ecu = manager.create("Cockpit_MPU", "MPU", binary["id"])
    manager.start(ecu.id)
    try:
        time.sleep(2)
        a = manager.read_variable(ecu.id, "tick_count")["value"]
        time.sleep(0.5)
        b = manager.read_variable(ecu.id, "tick_count")["value"]
        assert (b - a) % 2 ** 32 > 0                         # the guest kept counting
        manager.write_variable(ecu.id, "opensdv_setpoint", "u32", 0)
        time.sleep(0.2)
        c = manager.read_variable(ecu.id, "tick_count")["value"]
        time.sleep(0.3)
        d = manager.read_variable(ecu.id, "tick_count")["value"]
        assert d == c                                        # with a zero increment the counter is frozen
    finally:
        manager.stop(ecu.id)


@vcan0
def test_uds_ecu_reset_restores_default_state_and_calls_back():
    calls = []
    server = UdsServer("vcan0", req_id=0x7E6, resp_id=0x7EE, s3_timeout=60, on_reset=lambda: calls.append(1))
    server.start()
    client = UdsClient("vcan0", req_id=0x7E6, resp_id=0x7EE, timeout=2.0)
    try:
        assert client.request(bytes.fromhex("1003"))[0] == 0x50
        assert server.session == 0x03
        assert client.request(bytes.fromhex("1101")) == bytes([0x51, 0x01])
        time.sleep(0.2)
        assert calls == [1] and server.session == 0x01
        assert client.request(bytes.fromhex("1104"))[0] == 0x7F       # unsupported reset type
    finally:
        client.close()
        server.stop()


@vcan0
def test_flexray_static_slots_keep_a_fixed_period():
    rx = can_io.open_socket("vcan0", recv_own=True, timeout=0.05)
    fr = FlexRayCluster("vcan0", 20, [{"slot": 1, "data": "01"}, {"slot": 2, "data": "02"}])
    fr.start()
    stamps = []
    end = time.time() + 1.5
    try:
        while time.time() < end:
            try:
                cid, _ = can_io.decode(rx.recv(can_io.RECV_SIZE))
                if cid == 0x701:
                    stamps.append(time.monotonic())
            except TimeoutError:
                pass
    finally:
        fr.stop()
        rx.close()
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert len(gaps) > 30
    assert abs(statistics.mean(gaps) - 0.020) < 0.001
    assert statistics.pstdev(gaps) < 0.002


A2L_TEXT = """ASAP2_VERSION 1 71
/begin PROJECT demo ""
/begin MEASUREMENT tick_count "" ULONG NO_COMPU_METHOD 0 0 0 4294967295 ECU_ADDRESS 0x40080110 /end MEASUREMENT
/begin CHARACTERISTIC setpoint "" VALUE 0x4008010C 0 NO_COMPU_METHOD 0 0 DATATYPE ULONG /end CHARACTERISTIC
/begin CHARACTERISTIC unsupported "" VALUE 0x40080000 0 /end CHARACTERISTIC
/end PROJECT
"""


@requires_qemu
def test_a2l_names_address_variables_and_protect_measurements():
    from opensdv.web.api_platform import manager
    binary = manager.store.add("aarch64_virt_hello.elf", SAMPLE.read_bytes())
    ecu = manager.create("A2L_MPU", "MPU", binary["id"])
    manager.start(ecu.id)
    try:
        time.sleep(2)
        summary = manager.load_a2l(ecu.id, A2L_TEXT)
        assert summary == {"variables": 2, "skipped": 1, "measurements": 1, "characteristics": 1}
        m = manager.read_variable(ecu.id, "tick_count")
        assert m["kind"] == "MEASUREMENT" and m["address"] == "0x40080110"
        with pytest.raises(ValueError):
            manager.write_variable(ecu.id, "tick_count", "u32", 1)
        manager.write_variable(ecu.id, "setpoint", "u32", 0)
        assert manager.read_variable(ecu.id, "setpoint")["value"] == 0
    finally:
        manager.stop(ecu.id)


# ---- VEcuManager.reset() unit tests (no QEMU needed) ----------------------

def test_vecu_manager_reset_raises_when_not_running():
    from opensdv.targets.vecu import VEcuManager
    mgr = VEcuManager()
    binary = mgr.store.add("dummy.bin", bytes(64))
    ecu = mgr.create("test", "MPU", binary["id"])
    with pytest.raises(RuntimeError, match="not running"):
        mgr.reset(ecu.id)


def test_vecu_manager_reset_raises_for_unknown_ecu():
    from opensdv.targets.vecu import VEcuManager
    mgr = VEcuManager()
    with pytest.raises(KeyError):
        mgr.reset("does-not-exist")


def test_vecu_manager_reset_calls_target_reset():
    """reset() delegates to QemuTarget.reset() when the target is running."""
    from opensdv.targets.vecu import VEcuManager
    mgr = VEcuManager()
    binary = mgr.store.add("dummy.bin", bytes(64))
    ecu = mgr.create("test", "MPU", binary["id"])

    calls = []

    class _FakeTarget:
        kind = "QEMU"
        def running(self): return True
        def reset(self): calls.append(1)

    ecu.target = _FakeTarget()
    mgr.reset(ecu.id)
    assert calls == [1]


def test_vecu_manager_reset_raises_for_target_without_reset():
    """reset() raises for a target that has no reset() method (e.g. Renode MCU)."""
    from opensdv.targets.vecu import VEcuManager
    mgr = VEcuManager()
    binary = mgr.store.add("dummy.bin", bytes(64))
    ecu = mgr.create("test", "MCU", binary["id"])

    class _FakeRenode:
        kind = "Renode"
        def running(self): return True

    ecu.target = _FakeRenode()
    ecu.platform = "MCU"
    with pytest.raises(RuntimeError, match="MPU.*QEMU"):
        mgr.reset(ecu.id)


# ---- QemuTimeController micro-step unit tests (no QEMU needed) -------------

def test_qemu_time_controller_step_raises_without_icount():
    """step() raises RuntimeError when icount_shift is not set in the target config."""
    from opensdv.targets.targets import QemuTimeController

    class _FakeTarget:
        config = {}
        def vm_status(self): return "running"

    ctl = QemuTimeController(_FakeTarget())
    with pytest.raises(RuntimeError, match="icount_shift"):
        ctl.step(1e-6)


def test_qemu_time_controller_step_raises_for_too_large_step():
    """step() raises ValueError when seconds exceeds STEP_MAX_S (10 µs)."""
    from opensdv.targets.targets import QemuTimeController

    class _FakeTarget:
        config = {"icount_shift": 4}
        def vm_status(self): return "paused"
        def pause(self): pass
        def _gdb_client(self): return None

    ctl = QemuTimeController(_FakeTarget())
    with pytest.raises(ValueError, match="too large"):
        ctl.step(0.001)  # 1 ms >> 10 µs cap


def test_qemu_time_controller_step_calls_single_step_correct_number_of_times():
    """step(seconds) executes round(seconds / ns_per_step * 1e9) GDB single-steps."""
    from opensdv.targets.targets import QemuTimeController

    single_step_calls = []

    class _FakeGdb:
        def single_step(self): single_step_calls.append(1)

    class _FakeTarget:
        config = {"icount_shift": 4}  # 2^4 = 16 ns per step
        time_paused = False
        def vm_status(self): return "paused"
        def pause(self): pass
        def _gdb_client(self): return _FakeGdb()

    ctl = QemuTimeController(_FakeTarget())
    # 160 ns / 16 ns/step = 10 steps
    ctl.step(160e-9)
    assert len(single_step_calls) == 10


def test_qemu_time_controller_describe_reports_stepping_when_icount_configured():
    """describe() reports stepping=True and icount_ns_per_step when icount_shift is set."""
    from opensdv.targets.targets import QemuTimeController

    class _FakeTarget:
        config = {"icount_shift": 4}
        def vm_status(self): return "running"

    ctl = QemuTimeController(_FakeTarget())
    info = ctl.describe()
    assert info["stepping"] is True
    assert info["icount_ns_per_step"] == 16  # 2^4
