"""The MVP exit test from OPENSDV_ROADMAP.md: one project with two MCU vECUs and one MPU vECU,
a CAN bus and a virtual Ethernet switch; a diagnostic flash runs from a test unit; the vECU's
internal variables are checked in virtual time; the run produces a JUnit file from the command
line. Everything through `python3 -m opensdv test`, with no manual steps.

Runs the real CLI as a subprocess, the same way test_cli_test_runner.py does. Uses a short,
dedicated runtime directory outside pytest's own tmp_path tree: QEMU's monitor is a Unix socket,
and Unix socket paths are limited to 108 bytes, which a deeply nested pytest tmp_path can exceed.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from opensdv import PROJECT_ROOT
from opensdv.config import find_qemu, find_renode
from opensdv.core.channels import present_bridge, present_tap_devices

requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
requires_qemu = pytest.mark.skipif(find_qemu("aarch64") is None, reason="qemu-system-aarch64 not installed")
requires_tap = pytest.mark.skipif(
    not (present_tap_devices() and present_bridge("br0")),
    reason="TAP devices and br0 not set up; see deploy/opensdv-tap.service")

SAMPLES = PROJECT_ROOT / "opensdv" / "samples"
SCRIPTS_DIR = SAMPLES / "mvp_exit_test"


def _binary(ref, rel_path):
    data = (SAMPLES / rel_path).read_bytes()
    return {"ref": ref, "filename": Path(rel_path).name, "load_address": 0,
            "data": base64.b64encode(data).decode()}


def _build_project(path):
    doc = {
        "format": "opensdv-project", "version": 1, "name": "mvp-exit-test",
        "saved": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "dbcs": [], "faults": [], "eut": None,
        "binaries": [
            _binary(0, "stm32f4_hello/stm32f4_hello.elf"),
            _binary(1, "stm32f4_dio/stm32f4_dio.elf"),
            _binary(2, "aarch64_virt_hello/aarch64_virt_hello.elf"),
        ],
        "vecus": [
            {"name": "Engine_MCU", "platform": "MCU", "binary": 0, "config": {}, "auto_start": False},
            {"name": "Body_MCU", "platform": "MCU", "binary": 1, "config": {}, "auto_start": False},
            {"name": "Cockpit_MPU", "platform": "MPU", "binary": 2, "config": {}, "auto_start": False},
        ],
        "can_nodes": [
            {"name": "Speed_Sensor", "role": "ECU", "auto_start": False,
             "tx_messages": [{"id": 0x300, "data": "0102030405060708", "period_ms": 100}]},
        ],
        "scripts": [{"name": p.name, "text": p.read_text()} for p in sorted(SCRIPTS_DIR.glob("*.py"))],
    }
    path.write_text(json.dumps(doc))


@requires_renode
@requires_qemu
@requires_tap
@pytest.mark.timeout(360)
def test_mvp_exit_scenario_passes_end_to_end(tmp_path):
    project = tmp_path / "mvp-exit-test.opensdv.json"
    _build_project(project)
    junit = tmp_path / "junit.xml"

    runtime = Path(tempfile.mkdtemp(prefix="osdv-mvp-"))  # short path: QEMU's monitor socket is AF_UNIX
    try:
        env = {**os.environ, "PYTHONPATH": str(PROJECT_ROOT), "OPENSDV_RUNTIME": str(runtime)}
        r = subprocess.run([sys.executable, "-m", "opensdv", "test", str(project), "--junit", str(junit)],
                           capture_output=True, text=True, timeout=300, cwd=str(PROJECT_ROOT), env=env)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Summary: 16 passed, 0 failed, 0 errors" in r.stdout

        root = ET.parse(junit).getroot()
        assert root.get("tests") == "16" and root.get("failures") == "0" and root.get("errors") == "0"
        names = {c.get("name") for c in root.iter("testcase")}
        assert "Engine_MCU starts on Renode and boots real STM32F4 firmware" in names
        assert "Cockpit_MPU starts on QEMU and boots real AArch64 firmware" in names
        assert "A full flash sequence writes a 256-byte image and it reads back correctly" in names
        assert "Stepping the clock by an exact amount advances tick_count accordingly" in names
        assert "The virtual Ethernet switch (TAP + bridge) is up for the MPU vECU" in names
    finally:
        shutil.rmtree(runtime, ignore_errors=True)
