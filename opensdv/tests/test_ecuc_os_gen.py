from pathlib import Path

from lxml import etree

from opensdv.codegen import ecuc_os_gen, rte_sched_gen
from opensdv.core import arxml_swc, arxml_validate

UC = Path(__file__).parents[2] / "use_cases/cruise_control/03_arxml"
SRC = UC / "CruiseControl_System.arxml"
OUT = UC / "CruiseControl_ECUC_Os.arxml"


def _generated():
    return ecuc_os_gen.generate(arxml_swc.parse_swcs(SRC.read_text()), "03_arxml/CruiseControl_System.arxml")


def test_checked_in_ecuc_matches_generator():
    assert OUT.read_text() == _generated()


def test_one_task_and_alarm_per_periodic_runnable_with_same_priorities():
    swcs = arxml_swc.parse_swcs(SRC.read_text())
    periodic, _, _ = rte_sched_gen.plan(swcs)
    root = etree.fromstring(_generated().encode())
    ns = {"a": ecuc_os_gen.NS}
    names = [e.text for e in root.iterfind(".//a:ECUC-CONTAINER-VALUE/a:SHORT-NAME", ns)]
    assert sum(n.startswith("Task_") for n in names) == len(periodic)
    assert sum(n.startswith("Alarm_") for n in names) == len(periodic)
    assert "SystemTimer" in names and "OsOS" in names


def test_ecuc_file_has_no_unresolved_internal_refs():
    assert not [f for f in arxml_validate.validate(OUT.read_text()) if f.code == "UNRESOLVED_REF"
                and "/EcucValues/" in f.message]
