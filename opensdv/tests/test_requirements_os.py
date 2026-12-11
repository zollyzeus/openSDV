"""Host-platform requirements SW-OS-001, SW-OS-003 and SW-OS-004, checked without a live ECU.

SW-OS-001  the MCP server registers the eight QNX-specific tools
SW-OS-003  the VSS gateway maps COVESA VSS paths (Vehicle.Speed, Vehicle.ADAS.CruiseControl.*) to UDS DIDs
SW-OS-004  the security scanner has >=6 UDS security tests, covers STRIDE categories, renders a TARA report
"""
import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SEC_DIR = ROOT / "use_cases/cruise_control/14_security"

QNX_TOOLS = {"qnx_ecu_status", "qnx_send_uds", "qnx_read_speed", "qnx_read_cc_state",
             "qnx_set_cc_target", "qnx_enable_cc", "qnx_someip_snapshot", "qnx_run_scenario"}


def test_sw_os_001_mcp_server_registers_the_eight_qnx_tools():
    pytest.importorskip("mcp.server.fastmcp", reason="the mcp SDK is not installed")
    from opensdv import mcp_server
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert QNX_TOOLS <= names, f"missing: {QNX_TOOLS - names}"
    assert len([n for n in names if n.startswith("qnx_")]) >= 8


def test_sw_os_003_vss_paths_map_to_the_cruise_control_dids():
    from opensdv.vss_gateway import VssSignalCatalog
    cat = VssSignalCatalog().load()
    assert cat.lookup("Vehicle.Speed").uds_did == 0x0101
    cc = {s.path: s.uds_did for s in cat.signals() if s.path.startswith("Vehicle.ADAS.CruiseControl.")}
    assert set(cc) >= {"Vehicle.ADAS.CruiseControl.IsActive", "Vehicle.ADAS.CruiseControl.IsEnabled",
                       "Vehicle.ADAS.CruiseControl.SpeedSet"}
    assert set(cc.values()) == {0x0102}
    assert cat.lookup("Vehicle.Not.A.Signal") is None


def test_sw_os_003_every_signal_has_a_path_and_a_data_type():
    from opensdv.vss_gateway import VssSignalCatalog
    sigs = VssSignalCatalog().load().signals()
    assert len(sigs) >= 4
    assert all(s.path.startswith("Vehicle.") and s.datatype for s in sigs)
    assert len({s.path for s in sigs}) == len(sigs)


@pytest.fixture(scope="module")
def sec():
    sys.path.insert(0, str(SEC_DIR))
    try:
        import security_tests
    finally:
        sys.path.remove(str(SEC_DIR))
    return security_tests


def _cases(sec):
    return [getattr(sec, f"TC_SEC_00{i}") for i in range(1, 7)]


def test_sw_os_004_six_security_cases_with_distinct_stride_categories(sec):
    cases = _cases(sec)
    assert len(cases) >= 6
    letters = {c.tara.stride for c in cases}
    assert letters <= set("STRIDE")
    assert len(letters) >= 5, letters
    assert all(c.tara.threat and c.tara.defense and c.tara.attack_vector for c in cases)


def test_sw_os_004_report_contains_a_tara_table_row_per_case(sec):
    from opensdv.diaglib import DiagResult
    from opensdv.seclib import SecurityReport
    rep = SecurityReport("t", {"ECU": "x"})
    for c in _cases(sec):
        r = DiagResult(tc_id=c.id, tc_name=c.name, description="", verdict="PASS")
        r._tara = c.tara
        rep.results.append(r)
    html = rep.to_html()
    assert "tara-table" in html
    for c in _cases(sec):
        assert c.id in html and c.tara.threat.split()[0] in html
