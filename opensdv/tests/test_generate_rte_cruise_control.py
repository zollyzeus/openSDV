"""Phase 4 items 2-3: the generated RTE stubs actually wire into the Application-layer code
(replacing direct g_can_bus access) and the whole thing still builds.

Regenerates use_cases/cruise_control/06_src/RTE/* from the real ARXML (proving generate_rte.py's
signal_map still covers every port/data-element the file declares) and compiles the SiL target
end to end with host gcc, the same build `make sil` runs — a real compile+link, not a mock.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[2]
CC_DIR = REPO_ROOT / "use_cases" / "cruise_control"
GENERATE_SCRIPT = CC_DIR / "03_arxml" / "generate_rte.py"

requires_host_gcc = pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not found")


def test_generate_rte_runs_clean_against_real_arxml():
    result = subprocess.run([sys.executable, str(GENERATE_SCRIPT)],
                             capture_output=True, text=True, cwd=str(CC_DIR))
    assert result.returncode == 0, f"generate_rte.py failed:\n{result.stderr}"
    assert "Rte_CC_Controller.h" in result.stdout
    assert "Rte_Steering_Actuator.h" in result.stdout
    assert "Rte_BCM_Sensors.h" in result.stdout
    assert "Rte_HU_CC_Interface.h" in result.stdout
    assert "Rte_IC_Renderer.h" in result.stdout

    rte_dir = CC_DIR / "06_src" / "RTE"
    for swc in ("CC_Controller", "Steering_Actuator", "BCM_Sensors", "HU_CC_Interface", "IC_Renderer"):
        assert (rte_dir / f"Rte_{swc}.h").exists()
        assert (rte_dir / f"Rte_{swc}.c").exists()
    assert (rte_dir / "Rte_Type.h").exists()


@requires_host_gcc
def test_application_layer_no_longer_touches_g_can_bus_directly():
    """The whole point of item 2: Rte_Read_*/Rte_Write_* calls replace direct g_can_bus access
    in every Application-layer source file, not just some of them."""
    app_dir = CC_DIR / "06_src" / "Application"
    offenders = []
    for c_file in app_dir.glob("*/*.c"):
        if "g_can_bus" in c_file.read_text():
            offenders.append(str(c_file.relative_to(REPO_ROOT)))
    assert offenders == [], f"still touches g_can_bus directly: {offenders}"


@requires_host_gcc
def test_sil_build_compiles_and_links(tmp_path):
    """The same build `make sil` runs, via gcc directly so the test doesn't depend on make
    being installed. A successful link proves the RTE stubs' signatures actually match what the
    Application layer calls (a mismatch would be a compile error, not a silent bug)."""
    subprocess.run([sys.executable, str(GENERATE_SCRIPT)], check=True, cwd=str(CC_DIR))

    srcs = [
        "06_src/Application/CruiseControl/CruiseControl.c",
        "06_src/Application/SteeringController/SteeringController.c",
        "06_src/Application/InstrumentCluster/InstrumentCluster.c",
        "06_src/Application/HeadUnit/HeadUnit.c",
        "06_src/Application/BodyControl/BodyControl.c",
        "06_src/BSW/ComStack/Can_Com.c",
        "06_src/BSW/OS/Os_Hooks.c",
        "06_src/RTE/Rte_CC_Controller.c",
        "06_src/RTE/Rte_Steering_Actuator.c",
        "06_src/RTE/Rte_IC_Renderer.c",
        "06_src/RTE/Rte_HU_CC_Interface.c",
        "06_src/RTE/Rte_BCM_Sensors.c",
        "06_src/Platform/main.c",
        "third_party/FreeRTOS_Stubs/src/FreeRTOS_SiL.c",
    ]
    incs = [
        "-Ithird_party/FreeRTOS_Stubs/include", "-I06_src/include", "-I06_src/BSW/ComStack",
        "-I06_src/RTE", "-I06_src/Application/CruiseControl",
        "-I06_src/Application/SteeringController", "-I06_src/Application/InstrumentCluster",
        "-I06_src/Application/HeadUnit", "-I06_src/Application/BodyControl",
    ]
    out_bin = tmp_path / "cc_usecase_sil"
    build = subprocess.run(
        ["gcc", "-B/usr/bin", "-g", "-Wall", "-Wextra", "-Wno-unused-parameter",
         "-DBUILD_SIL"] + incs + srcs + ["-o", str(out_bin), "-lpthread", "-lm"],
        capture_output=True, text=True, cwd=str(CC_DIR),
    )
    assert build.returncode == 0, f"SiL build failed:\n{build.stderr}"
    assert out_bin.exists()
