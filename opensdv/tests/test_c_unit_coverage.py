import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "tools/coverage_c.sh"


@pytest.mark.skipif(shutil.which("gcc") is None or shutil.which("gcov") is None, reason="gcc/gcov not installed")
def test_cruise_control_c_unit_tests_pass_with_line_coverage_gate():
    r = subprocess.run(["bash", str(SCRIPT), "90"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "all checks passed" in r.stdout
