"""rte_sched_gen (runnables -> OS tasks/alarms) and arxml_validate (structural checks)."""
import shutil
import subprocess
from pathlib import Path

import pytest

from opensdv.codegen import rte_sched_gen
from opensdv.core import arxml_swc, arxml_validate
from opensdv.core.arxml_swc import Runnable, Swc

ARXML = Path(__file__).parents[2] / "use_cases/cruise_control/03_arxml/CruiseControl_System.arxml"
OSEK = Path(__file__).parents[1] / "osek"


def test_plan_classifies_and_orders_rate_monotonic():
    swcs = {"A": Swc("A", runnables=[Runnable("A_Init", "A_Init"), Runnable("Slow", "slow", 0.1),
                                      Runnable("Fast", "fast", 0.01), Runnable("Orphan", "orphan")])}
    periodic, init, unscheduled = rte_sched_gen.plan(swcs)
    assert [r.name for _, r, _ in periodic] == ["Fast", "Slow"]
    assert [t for _, _, t in periodic] == [10, 100]
    assert [r.name for _, r in init] == ["A_Init"]
    assert [r.name for _, r in unscheduled] == ["Orphan"]


def test_shorter_period_gets_higher_priority():
    swcs = {"A": Swc("A", runnables=[Runnable("Slow", "slow", 0.1), Runnable("Fast", "fast", 0.01)])}
    src = rte_sched_gen.generate_sched_source(swcs, "x.arxml")
    assert "Os_AddTask(Os_TaskBody_Task_A_Fast, 2, 0)" in src
    assert "Os_AddTask(Os_TaskBody_Task_A_Slow, 1, 0)" in src
    assert "Os_AddAlarm(t, 100)" in src


def test_events_container_is_parsed():
    """PowerStateSWC declares its TIMING-EVENT in a generic <EVENTS> container."""
    swcs = arxml_swc.parse_swcs(ARXML.read_text())
    r = {x.name: x for x in swcs["PowerStateSWC"].runnables}
    assert r["RE_PowerState_10ms"].period_s == pytest.approx(0.01)


def test_cruise_control_schedule_contents():
    src = rte_sched_gen.generate_sched_source(arxml_swc.parse_swcs(ARXML.read_text()), "cc.arxml")
    assert "CruiseControl_Init();" in src and "Task_CC_Controller_CC_Run" in src
    assert "NOT SCHEDULED" in src and "RE_NvM_WriteAll" in src


@pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not installed")
def test_generated_schedule_compiles_against_os_shim(tmp_path):
    src = rte_sched_gen.generate_sched_source(arxml_swc.parse_swcs(ARXML.read_text()), "cc.arxml")
    (tmp_path / "Rte_Sched.c").write_text(src)
    r = subprocess.run(["gcc", "-fsyntax-only", "-Wall", f"-I{OSEK}", str(tmp_path / "Rte_Sched.c")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_validate_flags_duplicates_and_unresolved_refs():
    xml = """<AUTOSAR xmlns="http://autosar.org/schema/r4.0"><AR-PACKAGES>
      <AR-PACKAGE><SHORT-NAME>P</SHORT-NAME><ELEMENTS>
        <X><SHORT-NAME>a</SHORT-NAME></X><X><SHORT-NAME>a</SHORT-NAME></X>
        <Y><SHORT-NAME>b</SHORT-NAME><TYPE-TREF DEST="X">/P/missing</TYPE-TREF>
           <OK-TREF DEST="X">/P/a</OK-TREF><EXT-TREF DEST="X">/AUTOSAR_Platform/T</EXT-TREF></Y>
      </ELEMENTS></AR-PACKAGE></AR-PACKAGES></AUTOSAR>"""
    codes = {(f.severity, f.code) for f in arxml_validate.validate(xml)}
    assert ("error", "DUP_SHORT_NAME") in codes
    assert ("error", "UNRESOLVED_REF") in codes
    assert ("info", "EXTERNAL_REF") in codes
    assert sum(1 for f in arxml_validate.validate(xml) if f.code == "UNRESOLVED_REF") == 1


def test_validate_cruise_control_is_clean():
    """The hand-written ARXML must have no unresolved references or duplicate short names."""
    f = arxml_validate.validate(ARXML.read_text())
    unresolved = {x.message.split("-> ")[1] for x in f if x.code == "UNRESOLVED_REF"}
    assert unresolved == set()
    assert not any(x.code == "DUP_SHORT_NAME" for x in f)
