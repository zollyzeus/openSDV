import shutil
import subprocess
from pathlib import Path

import pytest

UC = Path(__file__).parents[2] / "use_cases/cruise_control"


@pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not installed")
def test_ic_decoder_reads_cc_command_as_the_com_layer_packs_it(tmp_path):
    ic = UC / "09_vecu/ic_display"
    inc = [f"-I{p}" for p in (ic, UC / "06_src/include", UC / "06_src/BSW/ComStack", UC / "06_src/BSW/MCAL",
                              UC / "06_src/RTE", Path(__file__).parents[1] / "openhmi", Path(__file__).parents[1] / "vmcal")]
    exe = tmp_path / "t"
    srcs = [UC / "07_unit_tests/c/can_decode_test.c", ic / "can_decode.c", UC / "06_src/BSW/ComStack/Com_Cfg.c",
            UC / "06_src/BSW/ComStack/Can_Com.c"]
    b = subprocess.run(["gcc", "-B/usr/bin", *inc, *map(str, srcs), "-o", str(exe)], capture_output=True, text=True)
    assert b.returncode == 0, b.stderr[-2000:]
    r = subprocess.run([str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
