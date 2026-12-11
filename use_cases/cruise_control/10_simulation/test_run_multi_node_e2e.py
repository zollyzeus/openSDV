"""Phase 2 item 4: verify signals actually flow
bus -> CruiseControl vECU -> bus -> SteeringController/InstrumentCluster vECUs.

Full end-to-end: boots both real QEMU vECU binaries headless, runs the real multi-node Python
ECUs on vcan0, and asserts that a HeadUnit SET command produces a real CruiseControl state
change (observed via the CC vECU's own CC_Command frame on the bus) and a real
SteeringController speed response — not asserted in-process, but round-tripped through two
actual embedded binaries over real UART and a real SocketCAN bus.

Skipped unless vcan0, both vECU ELF binaries, and qemu-system-arm are all present — this is a
slow (tens of seconds), environment-dependent integration test, not part of the regular unit
test run.
"""
import os
import shutil
import subprocess
import sys
import time

import pytest

HERE = os.path.dirname(__file__)
CC_ELF = os.path.join(HERE, "..", "09_vecu", "cc_vecu", "cc_vecu.elf")
IC_ELF = os.path.join(HERE, "..", "09_vecu", "ic_display", "ic_display.elf")

_prereqs_missing = (
    not os.path.isdir("/sys/class/net/vcan0")
    or not os.path.isfile(CC_ELF)
    or not os.path.isfile(IC_ELF)
    or shutil.which("qemu-system-arm") is None
)
requires_e2e_env = pytest.mark.skipif(
    _prereqs_missing,
    reason="needs vcan0 + built cc_vecu.elf/ic_display.elf + qemu-system-arm",
)


@pytest.fixture
def qemu_vecus(tmp_path):
    cc_sock = str(tmp_path / "cc_vecu_uart.sock")
    ic_sock = str(tmp_path / "cc_ic_uart.sock")
    cc_proc = subprocess.Popen(
        ["qemu-system-arm", "-M", "versatilepb", "-cpu", "arm926", "-m", "128",
         "-kernel", CC_ELF, "-nographic",
         "-serial", "chardev:uart0",
         "-chardev", f"socket,id=uart0,path={cc_sock},server=on,wait=off", "-monitor", "none"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    ic_proc = subprocess.Popen(
        ["qemu-system-arm", "-M", "versatilepb", "-cpu", "arm926", "-m", "128",
         "-kernel", IC_ELF, "-display", "none",
         "-serial", "chardev:uart0",
         "-chardev", f"socket,id=uart0,path={ic_sock},server=on,wait=off", "-monitor", "none"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and not (os.path.exists(cc_sock) and os.path.exists(ic_sock)):
            time.sleep(0.1)
        assert os.path.exists(cc_sock), "CruiseControl vECU UART socket never appeared"
        assert os.path.exists(ic_sock), "InstrumentCluster vECU UART socket never appeared"
        yield cc_sock, ic_sock
    finally:
        cc_proc.terminate()
        ic_proc.terminate()
        cc_proc.wait(timeout=5)
        ic_proc.wait(timeout=5)


@requires_e2e_env
def test_headunit_set_command_flows_through_real_cc_vecu_to_steering(qemu_vecus):
    cc_sock, ic_sock = qemu_vecus
    sys.path.insert(0, HERE)
    import importlib
    e2e = importlib.import_module("run_multi_node_e2e")
    from multi_node_simulation import BusMirror, load_resolver
    import threading

    messages_by_id, _ = load_resolver()
    observer = BusMirror("vcan0", messages_by_id)
    observer.start()

    # HeadUnit's SET fires at its own tick 50 = 100ms steps * 50 = 5.0s simulated; give it a
    # little headroom for QEMU boot + bridge connect overhead before asserting.
    run_thread = threading.Thread(
        target=e2e.run,
        kwargs={"channel": "vcan0", "steps": 1100, "cc_socket": cc_sock, "ic_socket": ic_sock,
                "use_ic": True},
        daemon=True,
    )
    run_thread.start()
    try:
        deadline = time.monotonic() + 25.0
        cc_went_active = False
        steering_responded = False
        while time.monotonic() < deadline:
            if observer.get("CC_Command", "CCActive", default=0) == 1:
                cc_went_active = True
            if cc_went_active and observer.get("ActualSpeed", "ActualSpeed", default=0.0) > 1.0:
                steering_responded = True
                break
            time.sleep(0.2)
        assert cc_went_active, "CruiseControl vECU never reported CCActive=1 on the real bus"
        assert steering_responded, "SteeringController never responded with a nonzero ActualSpeed"
    finally:
        run_thread.join(timeout=10.0)
        observer.stop()
