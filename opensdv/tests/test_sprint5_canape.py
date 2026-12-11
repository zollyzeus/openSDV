"""Sprint 5: CANape core — COMPU_METHOD, CalSession, CDFX save/load, DAQ to MF4."""
import os
import tempfile
import pytest

A2L_SIMPLE = """\
/begin PROJECT test ""
/begin MODULE test ""

/begin COMPU_METHOD RPM_linear "" LINEAR "" "rpm"
  COEFFS 0 0.1 0 0 0 1
/end COMPU_METHOD

/begin COMPU_METHOD TEMP_rat "" RAT_FUNC "" "deg_C"
  COEFFS 0.0 0.5 0.0 1.0 0.0 0.0
/end COMPU_METHOD

/begin COMPU_METHOD IDENTICAL_method "" IDENTICAL "" ""
/end COMPU_METHOD

/begin RECORD_LAYOUT scalar_layout
  FNC_VALUES 1 UWORD
/end RECORD_LAYOUT

/begin MEASUREMENT EngineRPM "Engine speed" UWORD
  COMPU_METHOD RPM_linear
  ECU_ADDRESS 0x40000000
/end MEASUREMENT

/begin MEASUREMENT CoolantTemp "Coolant temperature" UBYTE
  COMPU_METHOD TEMP_rat
  ECU_ADDRESS 0x40000002
/end MEASUREMENT

/begin CHARACTERISTIC Setpoint "Speed setpoint" VALUE 0x40000010 scalar_layout
  COMPU_METHOD RPM_linear
  DATATYPE UWORD
/end CHARACTERISTIC

/begin CHARACTERISTIC Gain "Controller gain" VALUE 0x40000012 scalar_layout
  DATATYPE UWORD
/end CHARACTERISTIC

/end MODULE
/end PROJECT
"""

A2L_WITH_MAP = """\
/begin PROJECT test ""
/begin MODULE test ""

/begin COMPU_METHOD SPEED "" LINEAR "" "km/h"
  COEFFS 0 0.5 0 0 0 1
/end COMPU_METHOD

/begin RECORD_LAYOUT crv_layout
  FNC_VALUES 1 UBYTE
/end RECORD_LAYOUT

/begin CHARACTERISTIC SpeedCurve "Speed vs throttle" CURVE 0x40001000 crv_layout
  COMPU_METHOD SPEED
  DATATYPE UBYTE
/end CHARACTERISTIC

/begin CHARACTERISTIC ThrottleMap "Throttle 2D map" MAP 0x40002000 crv_layout
  DATATYPE UBYTE
/end CHARACTERISTIC

/end MODULE
/end PROJECT
"""

A2L_WITH_TAB = """\
/begin PROJECT test ""
/begin MODULE test ""

/begin COMPU_TAB gear_tab
  10.0 1.0
  25.0 2.0
  45.0 3.0
  70.0 4.0
/end COMPU_TAB

/begin COMPU_METHOD GearMethod "" TAB_INTP "" "gear"
  COMPU_TAB_REF gear_tab
/end COMPU_METHOD

/begin MEASUREMENT CurrentGear "Current gear" UBYTE
  COMPU_METHOD GearMethod
  ECU_ADDRESS 0x40000020
/end MEASUREMENT

/end MODULE
/end PROJECT
"""


# ---------------------------------------------------------------------------
# COMPU_METHOD parsing
# ---------------------------------------------------------------------------

def test_parse_compu_method_linear():
    from opensdv.core.a2l import parse_full
    _, cms, _, _, _ = parse_full(A2L_SIMPLE)
    assert "RPM_linear" in cms
    cm = cms["RPM_linear"]
    assert cm["conv_type"] == "LINEAR"
    assert cm["a"] == pytest.approx(0.0)
    assert cm["b"] == pytest.approx(0.1)


def test_parse_compu_method_rat_func():
    from opensdv.core.a2l import parse_full
    _, cms, _, _, _ = parse_full(A2L_SIMPLE)
    assert "TEMP_rat" in cms
    cm = cms["TEMP_rat"]
    assert cm["conv_type"] == "RAT_FUNC"
    assert len(cm["coeffs"]) == 6


def test_parse_compu_method_identical():
    from opensdv.core.a2l import parse_full
    _, cms, _, _, _ = parse_full(A2L_SIMPLE)
    assert cms["IDENTICAL_method"]["conv_type"] == "IDENTICAL"


def test_parse_compu_tab():
    from opensdv.core.a2l import parse_full
    _, _, tabs, _, _ = parse_full(A2L_WITH_TAB)
    assert "gear_tab" in tabs
    assert len(tabs["gear_tab"]) == 4


def test_variable_has_compu_method_ref():
    from opensdv.core.a2l import parse_full
    variables, _, _, _, _ = parse_full(A2L_SIMPLE)
    assert variables["EngineRPM"]["compu_method"] == "RPM_linear"
    assert variables["Gain"]["compu_method"] == ""


# ---------------------------------------------------------------------------
# Physical conversion: to_physical / to_internal
# ---------------------------------------------------------------------------

def test_to_physical_linear():
    from opensdv.core.a2l import to_physical
    cm = {"conv_type": "LINEAR", "a": 0.0, "b": 0.1}
    assert to_physical(1000.0, cm) == pytest.approx(100.0)


def test_to_internal_linear():
    from opensdv.core.a2l import to_internal
    cm = {"conv_type": "LINEAR", "a": 0.0, "b": 0.1}
    assert to_internal(100.0, cm) == pytest.approx(1000.0)


def test_to_physical_identical():
    from opensdv.core.a2l import to_physical
    cm = {"conv_type": "IDENTICAL"}
    assert to_physical(42.5, cm) == pytest.approx(42.5)


def test_to_physical_rat_func():
    from opensdv.core.a2l import to_physical
    # coeffs: 0.5*x / 1.0 → physical = 0.5 * internal
    cm = {"conv_type": "RAT_FUNC", "coeffs": [0.0, 0.5, 0.0, 1.0, 0.0, 0.0]}
    assert to_physical(10.0, cm) == pytest.approx(5.0)


def test_to_internal_rat_func_round_trip():
    from opensdv.core.a2l import to_physical, to_internal
    cm = {"conv_type": "RAT_FUNC", "coeffs": [0.0, 0.5, 0.0, 1.0, 0.0, 0.0]}
    internal = 100.0
    phys = to_physical(internal, cm)
    assert to_internal(phys, cm) == pytest.approx(internal, abs=1e-6)


def test_to_physical_tab_intp():
    from opensdv.core.a2l import to_physical, parse_full
    _, _, tabs, _, _ = parse_full(A2L_WITH_TAB)
    cm = {"conv_type": "TAB_INTP", "tab_ref": "gear_tab"}
    # At exact knot: 25.0 → 2.0
    assert to_physical(25.0, cm, tabs) == pytest.approx(2.0)
    # Interpolated: midway between 25.0 and 45.0 → midway between 2.0 and 3.0
    assert to_physical(35.0, cm, tabs) == pytest.approx(2.5)


# ---------------------------------------------------------------------------
# CalSession — offline (no XCP)
# ---------------------------------------------------------------------------

def test_cal_session_read_measurement_offline():
    from opensdv.calibration.session import CalSession
    sess = CalSession(A2L_SIMPLE)
    # inject internal value 500, physical should be 500 * 0.1 = 50.0
    sess.inject_value("EngineRPM", 500.0)
    assert sess.read_measurement("EngineRPM") == pytest.approx(50.0)


def test_cal_session_write_characteristic_offline():
    from opensdv.calibration.session import CalSession
    sess = CalSession(A2L_SIMPLE)
    # Write physical value 1500 rpm → internal 15000
    sess.write_characteristic("Setpoint", 1500.0)
    # Read back: inject the same internal value and read
    sess.inject_value("Setpoint", 15000.0)
    assert sess.read_measurement("Setpoint") == pytest.approx(1500.0, rel=1e-3)


def test_cal_session_snapshot_restore():
    from opensdv.calibration.session import CalSession
    sess = CalSession(A2L_SIMPLE)
    sess.write_characteristic("Gain", 10.0)
    sess.snapshot()
    sess.write_characteristic("Gain", 99.0)
    sess.restore_snapshot()
    # After restore, internal value should be back to 10
    assert sess._values.get("Gain") == pytest.approx(10.0)


def test_cal_session_variables():
    from opensdv.calibration.session import CalSession
    sess = CalSession(A2L_SIMPLE)
    meas = sess.measurements()
    chars = sess.characteristics()
    assert "EngineRPM" in meas
    assert "Setpoint" in chars
    assert "EngineRPM" not in chars


def test_cal_session_map_curve():
    from opensdv.calibration.session import CalSession
    sess = CalSession(A2L_WITH_MAP)
    sess.set_curve("SpeedCurve", [0.0, 50.0, 100.0], [0.0, 60.0, 120.0])
    axis, values = sess.get_curve("SpeedCurve")
    assert axis == [0.0, 50.0, 100.0]
    assert values == [0.0, 60.0, 120.0]


def test_cal_session_map_2d():
    from opensdv.calibration.session import CalSession
    sess = CalSession(A2L_WITH_MAP)
    x_ax = [0.0, 50.0, 100.0]
    y_ax = [0.0, 20.0]
    vals = [0.0, 10.0, 20.0, 30.0, 40.0, 50.0]
    sess.set_map("ThrottleMap", x_ax, y_ax, vals)
    gx, gy, gv = sess.get_map("ThrottleMap")
    assert gx == x_ax
    assert gy == y_ax
    assert gv == vals


# ---------------------------------------------------------------------------
# CDFX save / load — scalar
# ---------------------------------------------------------------------------

def test_cdfx_scalar_roundtrip():
    from opensdv.calibration.cdfx import CdfxFile, save_cdfx, load_cdfx
    f = CdfxFile()
    f.set_scalar("Setpoint", 1500.0, unit="rpm", description="Speed setpoint")
    with tempfile.NamedTemporaryFile(suffix=".cdfx", delete=False) as fh:
        path = fh.name
    try:
        save_cdfx(f, path)
        loaded = load_cdfx(path)
        assert loaded.scalar_value("Setpoint") == pytest.approx(1500.0)
        c = loaded.get("Setpoint")
        assert c.unit == "rpm"
    finally:
        os.unlink(path)


def test_cdfx_curve_roundtrip():
    from opensdv.calibration.cdfx import CdfxFile, save_cdfx, load_cdfx
    f = CdfxFile()
    f.set_curve("SpeedCurve", [0.0, 50.0, 100.0], [0.0, 60.0, 120.0], unit="km/h")
    with tempfile.NamedTemporaryFile(suffix=".cdfx", delete=False) as fh:
        path = fh.name
    try:
        save_cdfx(f, path)
        loaded = load_cdfx(path)
        c = loaded.get("SpeedCurve")
        assert c.type == "CURVE"
        assert c.axis[0] == pytest.approx([0.0, 50.0, 100.0])
        assert c.values == pytest.approx([0.0, 60.0, 120.0])
    finally:
        os.unlink(path)


def test_cdfx_map_roundtrip():
    from opensdv.calibration.cdfx import CdfxFile, save_cdfx, load_cdfx
    f = CdfxFile()
    f.set_map("TMap", [0.0, 50.0], [0.0, 25.0], [1.0, 2.0, 3.0, 4.0], unit="N")
    with tempfile.NamedTemporaryFile(suffix=".cdfx", delete=False) as fh:
        path = fh.name
    try:
        save_cdfx(f, path)
        loaded = load_cdfx(path)
        c = loaded.get("TMap")
        assert c.type == "MAP"
        assert len(c.axis) == 2
        assert c.values == pytest.approx([1.0, 2.0, 3.0, 4.0])
    finally:
        os.unlink(path)


def test_cdfx_xml_string():
    from opensdv.calibration.cdfx import CdfxFile
    f = CdfxFile()
    f.set_scalar("K", 42.0, unit="")
    xml = f.to_xml_string()
    assert "<CHARACTERISTIC" in xml
    assert 'name="K"' in xml
    assert "42.0" in xml


# ---------------------------------------------------------------------------
# CalSession → CDFX export / import
# ---------------------------------------------------------------------------

def test_session_to_cdfx():
    from opensdv.calibration.session import CalSession
    sess = CalSession(A2L_SIMPLE)
    sess.write_characteristic("Gain", 5.0)
    cdfx = sess.to_cdfx()
    c = cdfx.get("Gain")
    assert c is not None
    assert c.type == "VALUE"
    assert c.value == pytest.approx(5.0)


def test_session_from_cdfx():
    from opensdv.calibration.session import CalSession
    from opensdv.calibration.cdfx import CdfxFile
    sess = CalSession(A2L_SIMPLE)
    cdfx = CdfxFile()
    cdfx.set_scalar("Gain", 7.0)
    sess.from_cdfx(cdfx)
    assert sess._values.get("Gain") == pytest.approx(7.0)


# ---------------------------------------------------------------------------
# DAQ to MF4
# ---------------------------------------------------------------------------

def test_daq_inject_and_save():
    pytest.importorskip("asammdf")
    from opensdv.calibration.daq_mf4 import DaqMf4Recorder
    from opensdv.core.a2l import parse
    vars_ = parse(A2L_SIMPLE)
    rec = DaqMf4Recorder(a2l_vars=vars_)
    rec.add_measurement("EngineRPM")
    rec.start()
    for i in range(10):
        rec.inject("EngineRPM", float(i * 100), timestamp=float(i) * 0.01)
    rec.stop()
    assert rec.sample_count("EngineRPM") == 10
    with tempfile.NamedTemporaryFile(suffix=".mf4", delete=False) as fh:
        path = fh.name
    try:
        result = rec.save(path)
        assert result["channels"] == 1
        assert os.path.exists(path)
    finally:
        os.unlink(path)


def test_daq_context_manager():
    pytest.importorskip("asammdf")
    from opensdv.calibration.daq_mf4 import DaqMf4Recorder
    rec = DaqMf4Recorder()
    rec._samples["TestCh"] = []
    with rec:
        rec.inject("TestCh", 1.0, timestamp=0.0)
        rec.inject("TestCh", 2.0, timestamp=0.1)
    assert rec.sample_count("TestCh") == 2


A2L_WITH_VTAB = """
/begin COMPU_VTAB gear_map "" TAB_VERB 4
    0 "Park"
    1 "Drive"
    2 "Reverse"
    3 "Neutral"
/end COMPU_VTAB

/begin COMPU_METHOD gear_method "" TAB_VERB "" "gear"
    COMPU_TAB_REF gear_map
/end COMPU_METHOD

/begin MEASUREMENT gear_pos "" UBYTE
    ECU_ADDRESS 0x40000010
    COMPU_METHOD gear_method
/end MEASUREMENT
"""


def test_parse_compu_vtab():
    from opensdv.core.a2l import _parse_compu_vtabs
    vtabs = _parse_compu_vtabs(A2L_WITH_VTAB)
    assert "gear_map" in vtabs
    assert vtabs["gear_map"][0] == "Park"
    assert vtabs["gear_map"][2] == "Reverse"
    assert len(vtabs["gear_map"]) == 4


def test_to_physical_tab_verb():
    from opensdv.core.a2l import parse_full, to_physical
    _, cms, _, _, vtabs = parse_full(A2L_WITH_VTAB)
    cm = cms["gear_method"]
    assert to_physical(0.0, cm, vtabs=vtabs) == "Park"
    assert to_physical(1.0, cm, vtabs=vtabs) == "Drive"
    assert to_physical(2.0, cm, vtabs=vtabs) == "Reverse"
    assert to_physical(3.0, cm, vtabs=vtabs) == "Neutral"


def test_to_physical_tab_verb_unknown_key():
    from opensdv.core.a2l import parse_full, to_physical
    _, cms, _, _, vtabs = parse_full(A2L_WITH_VTAB)
    cm = cms["gear_method"]
    # Unknown key returns str(key)
    assert to_physical(99.0, cm, vtabs=vtabs) == "99"


def test_cal_session_read_measurement_tab_verb():
    from opensdv.calibration.session import CalSession
    session = CalSession(A2L_WITH_VTAB)
    session.inject_value("gear_pos", 1.0)
    label = session.read_measurement("gear_pos")
    assert label == "Drive"


def test_daq_mf4_read_back():
    pytest.importorskip("asammdf")
    import numpy as np
    from asammdf import MDF
    from opensdv.calibration.daq_mf4 import DaqMf4Recorder
    rec = DaqMf4Recorder()
    rec._samples["V"] = [(0.0, 10.0), (0.1, 20.0), (0.2, 30.0)]
    rec._channels = [{"name": "V", "address": 0, "type": "f32", "event": 0}]
    with tempfile.NamedTemporaryFile(suffix=".mf4", delete=False) as fh:
        path = fh.name
    try:
        rec.save(path)
        mdf = MDF(path)
        ch = mdf.get("V")
        assert len(ch.samples) == 3
        assert ch.samples[1] == pytest.approx(20.0)
    finally:
        os.unlink(path)
