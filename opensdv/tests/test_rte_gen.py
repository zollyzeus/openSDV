"""opensdv/codegen/rte_gen.py: ARXML-to-C RTE port-access stub generation."""
import pytest

from opensdv.core.arxml_swc import DataElement, Interface, Port, Swc
from opensdv.codegen import rte_gen


@pytest.fixture
def interfaces():
    return {
        "SRI_Foo": Interface(name="SRI_Foo", data_elements=[DataElement("FooValue", "uint8")]),
        "SRI_Bar": Interface(name="SRI_Bar", data_elements=[
            DataElement("BarValue", "boolean"), DataElement("BarState", "MyEnum_T"),
        ]),
    }


@pytest.fixture
def swc():
    return Swc(name="Widget", ports=[
        Port(name="RPort_Foo", direction="R", interface_name="SRI_Foo"),
        Port(name="PPort_Bar", direction="P", interface_name="SRI_Bar"),
    ])


def test_c_type_maps_base_types_and_passes_through_custom():
    assert rte_gen.c_type("uint8") == "uint8"
    assert rte_gen.c_type("boolean") == "uint8"
    assert rte_gen.c_type("MyEnum_T") == "MyEnum_T"


def test_rte_function_naming(swc):
    r_port = Port(name="RPort_Foo", direction="R", interface_name="SRI_Foo")
    p_port = Port(name="PPort_Bar", direction="P", interface_name="SRI_Bar")
    de = DataElement("FooValue", "uint8")
    assert rte_gen.rte_function_name(swc, r_port, de) == "Rte_Widget_Read_RPort_Foo_FooValue"
    assert rte_gen.rte_function_name(swc, p_port, de) == "Rte_Widget_Write_PPort_Bar_FooValue"


def test_header_declares_read_and_write_signatures(swc, interfaces):
    header = rte_gen.generate_rte_header(swc, interfaces, source_name="test.arxml")
    assert "Std_ReturnType Rte_Widget_Read_RPort_Foo_FooValue(uint8 *data);" in header
    assert "Std_ReturnType Rte_Widget_Write_PPort_Bar_BarValue(uint8 data);" in header
    assert "Std_ReturnType Rte_Widget_Write_PPort_Bar_BarState(MyEnum_T data);" in header
    assert "#ifndef RTE_WIDGET_H" in header
    assert "#endif /* RTE_WIDGET_H */" in header


def test_header_unknown_interface_is_skipped():
    # ClientServerInterface ports and missing SR interfaces are skipped, not an error.
    bad_swc = Swc(name="Widget", ports=[Port(name="RPort_X", direction="R", interface_name="Nope")])
    header = rte_gen.generate_rte_header(bad_swc, {}, source_name="test.arxml")
    assert "RPort_X" not in header
    assert "#ifndef RTE_WIDGET_H" in header


def test_source_requires_explicit_signal_map(swc, interfaces):
    with pytest.raises(KeyError):
        rte_gen.generate_rte_source(swc, interfaces, signal_map={}, source_name="test.arxml")


def test_source_partial_signal_map_raises(swc, interfaces):
    partial = {("SRI_Foo", "FooValue"): "foo_value"}
    with pytest.raises(KeyError):
        rte_gen.generate_rte_source(swc, interfaces, signal_map=partial, source_name="test.arxml")


def test_source_generates_read_and_write_bodies(swc, interfaces):
    signal_map = {
        ("SRI_Foo", "FooValue"): "foo_value",
        ("SRI_Bar", "BarValue"): "bar_value",
        ("SRI_Bar", "BarState"): "bar_state",
    }
    source = rte_gen.generate_rte_source(swc, interfaces, signal_map, source_name="test.arxml")
    assert '#include "Rte_Widget.h"' in source
    assert '#include "Can_Com.h"' in source
    assert "Std_ReturnType Rte_Widget_Read_RPort_Foo_FooValue(uint8 *data)" in source
    assert "*data = (uint8)g_can_bus.foo_value;" in source
    assert "return E_OK;" in source
    assert "Std_ReturnType Rte_Widget_Write_PPort_Bar_BarState(MyEnum_T data)" in source
    assert "g_can_bus.bar_state = data;" in source


def test_rte_type_header_defines_std_return_type():
    header = rte_gen.generate_rte_type_header()
    assert "typedef uint8 Std_ReturnType;" in header
    assert "#define E_OK      0u" in header
    assert "#define E_NOT_OK  1u" in header


def test_generate_rte_for_real_cruise_control_arxml():
    """End-to-end against the project's own ARXML: generation must succeed for every SWC once a
    complete signal_map is supplied, proving the generator handles the real file, not just a
    synthetic fixture."""
    import pathlib

    from opensdv.core import arxml_swc

    path = (pathlib.Path(__file__).parents[2] / "use_cases" / "cruise_control" /
            "03_arxml" / "CruiseControl_System.arxml")
    text = path.read_text()
    swcs = arxml_swc.parse_swcs(text)
    interfaces = arxml_swc.parse_interfaces(text)

    # Build a signal_map covering every (interface, data_element) any port in the file
    # references, by introspecting the file itself rather than hand-listing every signal.
    signal_map = {}
    for swc_obj in swcs.values():
        for port, de in rte_gen._port_elements(swc_obj, interfaces):
            signal_map[(port.interface_name, de.name)] = de.name.lower()

    for name, swc_obj in swcs.items():
        header = rte_gen.generate_rte_header(swc_obj, interfaces, source_name="CruiseControl_System.arxml")
        source = rte_gen.generate_rte_source(swc_obj, interfaces, signal_map,
                                              source_name="CruiseControl_System.arxml")
        assert f"RTE_{name.upper()}_H" in header
        assert f'#include "Rte_{name}.h"' in source
