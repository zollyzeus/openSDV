"""A2L subset parser: MEASUREMENT, CHARACTERISTIC with inline DATATYPE and via RECORD_LAYOUT."""
from opensdv.core import a2l

_INLINE_A2L = """
/begin MEASUREMENT tick_count "tick counter" UBYTE
  ECU_ADDRESS 0x40080110
/end MEASUREMENT

/begin CHARACTERISTIC setpoint "setpoint value"
  VALUE 0x4008010C DUMMY_LAYOUT
  DATATYPE UWORD
/end CHARACTERISTIC
"""

_RECORD_LAYOUT_A2L = """
/begin RECORD_LAYOUT S_UBYTE
  FNC_VALUES 1 UBYTE DIRECT INDEX_INCR
/end RECORD_LAYOUT

/begin RECORD_LAYOUT S_FLOAT32
  FNC_VALUES 1 FLOAT32_IEEE DIRECT INDEX_INCR
/end RECORD_LAYOUT

/begin RECORD_LAYOUT S_ULONG
  FNC_VALUES 1 ULONG DIRECT INDEX_INCR
/end RECORD_LAYOUT

/begin MEASUREMENT rpm "engine RPM" UWORD
  ECU_ADDRESS 0x40000100
/end MEASUREMENT

/begin CHARACTERISTIC gain "gain factor"
  VALUE 0x40000200 S_FLOAT32
  0.0
  NO_COMPU_METHOD
  0.0 1.0
/end CHARACTERISTIC

/begin CHARACTERISTIC threshold "threshold"
  VALUE 0x40000210 S_ULONG
  0.0
  NO_COMPU_METHOD
  0.0 4294967295.0
/end CHARACTERISTIC
"""

_MIXED_A2L = """
/begin RECORD_LAYOUT FL32
  FNC_VALUES 1 FLOAT32_IEEE DIRECT INDEX_INCR
/end RECORD_LAYOUT

/begin CHARACTERISTIC sensor_cal "calibrated sensor"
  VALUE 0x20001000 FL32
  0.0
  NO_COMPU_METHOD
  -100.0 100.0
/end CHARACTERISTIC

/begin CHARACTERISTIC override_cal "explicit datatype overrides layout"
  VALUE 0x20001004 FL32
  DATATYPE UBYTE
/end CHARACTERISTIC
"""


def test_inline_datatype_measurement():
    result = a2l.parse(_INLINE_A2L)
    assert "tick_count" in result
    assert result["tick_count"]["type"] == "u8"
    assert result["tick_count"]["address"] == 0x40080110
    assert result["tick_count"]["kind"] == "MEASUREMENT"


def test_inline_datatype_characteristic():
    result = a2l.parse(_INLINE_A2L)
    assert "setpoint" in result
    assert result["setpoint"]["type"] == "u16"
    assert result["setpoint"]["address"] == 0x4008010C
    assert result["setpoint"]["kind"] == "CHARACTERISTIC"


def test_record_layout_float32():
    result = a2l.parse(_RECORD_LAYOUT_A2L)
    assert "gain" in result
    assert result["gain"]["type"] == "f32"
    assert result["gain"]["address"] == 0x40000200


def test_record_layout_ulong():
    result = a2l.parse(_RECORD_LAYOUT_A2L)
    assert "threshold" in result
    assert result["threshold"]["type"] == "u32"
    assert result["threshold"]["address"] == 0x40000210


def test_record_layout_measurement_still_uses_inline_type():
    """MEASUREMENT blocks take their type from the description field, not RECORD_LAYOUT."""
    result = a2l.parse(_RECORD_LAYOUT_A2L)
    assert "rpm" in result
    assert result["rpm"]["type"] == "u16"


def test_inline_datatype_overrides_record_layout():
    """An explicit DATATYPE keyword takes precedence over the referenced RECORD_LAYOUT."""
    result = a2l.parse(_MIXED_A2L)
    assert result["sensor_cal"]["type"] == "f32"
    assert result["override_cal"]["type"] == "u8"


def test_characteristic_without_record_layout_or_datatype_is_skipped():
    """A CHARACTERISTIC with no resolvable type is counted in skipped, not added to result."""
    text = """
/begin CHARACTERISTIC no_type "no type"
  VALUE 0x1000 UNKNOWN_LAYOUT
/end CHARACTERISTIC
"""
    variables, skipped = a2l.parse_with_skips(text)
    assert "no_type" not in variables
    assert skipped == 1


def test_multiple_record_layouts_resolved_independently():
    """Multiple RECORD_LAYOUT definitions are each resolved correctly."""
    result = a2l.parse(_RECORD_LAYOUT_A2L)
    # gain uses S_FLOAT32, threshold uses S_ULONG — both present in the same file
    assert result["gain"]["type"] == "f32"
    assert result["threshold"]["type"] == "u32"
