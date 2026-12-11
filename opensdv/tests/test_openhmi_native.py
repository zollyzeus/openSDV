"""opensdv/openhmi's portable logic (canvas.c, text.c, widgets.c) has no architecture-specific
code, so it's verified here by compiling and running it natively on the host — fast, exact
pixel-level checks independent of the arm-none-eabi toolchain or QEMU. The hardware-specific
backends (backend_pl110.c, backend_ram.c, audio.c) are verified separately by booting real QEMU
binaries; see use_cases/cruise_control/09_vecu/.
"""
import shutil
import subprocess

import pytest

REPO_ROOT_OPENHMI = __file__.rsplit("/opensdv/tests/", 1)[0] + "/opensdv/openhmi"

requires_host_gcc = pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not found")


@requires_host_gcc
def test_canvas_native_suite_passes(tmp_path):
    binary = tmp_path / "test_canvas_native"
    compile_cmd = [
        "gcc", "-B/usr/bin", f"-I{REPO_ROOT_OPENHMI}", "-Wall", "-Wextra", "-Werror",
        "-o", str(binary),
        f"{REPO_ROOT_OPENHMI}/tests/test_canvas_native.c",
        f"{REPO_ROOT_OPENHMI}/canvas.c", f"{REPO_ROOT_OPENHMI}/text.c",
        f"{REPO_ROOT_OPENHMI}/widgets.c", "-lm",
    ]
    compiled = subprocess.run(compile_cmd, capture_output=True, text=True)
    assert compiled.returncode == 0, f"compile failed:\n{compiled.stderr}"

    run = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
    assert run.returncode == 0, f"native test run failed:\n{run.stdout}\n{run.stderr}"
    assert run.stdout.strip().endswith("OK")
