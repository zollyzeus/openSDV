"""opensdv/openhmi/pyqt_cluster_layout.c/pyqt_cluster_icons.c — real PyQtClusterDemo assets
(icon PNGs) and layout data (ZONE_COORDINATES, gear deck positions, TELL_TALES), imported so they
can be reused for demo/testing instead of re-authored by hand. Verified natively (no ARM
toolchain needed) against the real numbers in workshop3_1.py — see
opensdv/openhmi/tests/test_pyqt_cluster_layout_native.c for exactly what's checked.
"""
import shutil
import subprocess

import pytest

REPO_ROOT_OPENHMI = __file__.rsplit("/opensdv/tests/", 1)[0] + "/opensdv/openhmi"

requires_host_gcc = pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not found")


@requires_host_gcc
def test_pyqt_cluster_layout_native_suite_passes(tmp_path):
    binary = tmp_path / "test_pyqt_cluster_layout_native"
    compile_cmd = [
        "gcc", "-B/usr/bin", f"-I{REPO_ROOT_OPENHMI}", "-Wall", "-Wextra", "-Werror",
        "-o", str(binary),
        f"{REPO_ROOT_OPENHMI}/tests/test_pyqt_cluster_layout_native.c",
        f"{REPO_ROOT_OPENHMI}/pyqt_cluster_layout.c", f"{REPO_ROOT_OPENHMI}/pyqt_cluster_icons.c",
        f"{REPO_ROOT_OPENHMI}/chimes_catalog.c",
        f"{REPO_ROOT_OPENHMI}/deck.c", f"{REPO_ROOT_OPENHMI}/bitmap.c",
        f"{REPO_ROOT_OPENHMI}/zone.c", f"{REPO_ROOT_OPENHMI}/telltale.c",
        f"{REPO_ROOT_OPENHMI}/chime_player.c",
        f"{REPO_ROOT_OPENHMI}/canvas.c", f"{REPO_ROOT_OPENHMI}/text.c",
        f"{REPO_ROOT_OPENHMI}/widgets.c", f"{REPO_ROOT_OPENHMI}/tests/audio_stub.c", "-lm",
    ]
    compiled = subprocess.run(compile_cmd, capture_output=True, text=True)
    assert compiled.returncode == 0, f"compile failed:\n{compiled.stderr}"

    run = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
    assert run.returncode == 0, f"native test run failed:\n{run.stdout}\n{run.stderr}"
    assert run.stdout.strip().endswith("OK")
