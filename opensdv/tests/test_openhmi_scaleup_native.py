"""openHMI's scale-up additions — chime_player.c, chimes_catalog.c, deck.c, bitmap.c, zone.c,
telltale.c — are all architecture-independent, like canvas.c/text.c/widgets.c (see
test_openhmi_native.py). Verified here by compiling and running
opensdv/openhmi/tests/test_chime_player_native.c on the host against the audio_stub.c test
double, instead of the real PL041 driver.
"""
import shutil
import subprocess

import pytest

REPO_ROOT_OPENHMI = __file__.rsplit("/opensdv/tests/", 1)[0] + "/opensdv/openhmi"

requires_host_gcc = pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not found")


@requires_host_gcc
def test_chime_player_native_suite_passes(tmp_path):
    binary = tmp_path / "test_chime_player_native"
    compile_cmd = [
        "gcc", "-B/usr/bin", f"-I{REPO_ROOT_OPENHMI}", "-Wall", "-Wextra", "-Werror",
        "-o", str(binary),
        f"{REPO_ROOT_OPENHMI}/tests/test_chime_player_native.c",
        f"{REPO_ROOT_OPENHMI}/tests/audio_stub.c",
        f"{REPO_ROOT_OPENHMI}/chime_player.c", f"{REPO_ROOT_OPENHMI}/chimes_catalog.c",
        f"{REPO_ROOT_OPENHMI}/deck.c", f"{REPO_ROOT_OPENHMI}/bitmap.c",
        f"{REPO_ROOT_OPENHMI}/zone.c", f"{REPO_ROOT_OPENHMI}/telltale.c",
        f"{REPO_ROOT_OPENHMI}/canvas.c", f"{REPO_ROOT_OPENHMI}/text.c",
        f"{REPO_ROOT_OPENHMI}/widgets.c", "-lm",
    ]
    compiled = subprocess.run(compile_cmd, capture_output=True, text=True)
    assert compiled.returncode == 0, f"compile failed:\n{compiled.stderr}"

    run = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
    assert run.returncode == 0, f"native test run failed:\n{run.stdout}\n{run.stderr}"
    assert run.stdout.strip().endswith("OK")
