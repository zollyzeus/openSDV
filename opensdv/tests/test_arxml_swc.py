"""opensdv/core/arxml_swc.py: parsing APPLICATION-SW-COMPONENT-TYPE ports/runnables and
SENDER-RECEIVER-INTERFACE data elements out of ARXML."""
from opensdv.core import arxml_swc

SAMPLE = """<?xml version="1.0"?>
<AUTOSAR xmlns="http://autosar.org/schema/r4.0">
  <AR-PACKAGES>
    <AR-PACKAGE>
      <SHORT-NAME>SWC</SHORT-NAME>
      <ELEMENTS>
        <APPLICATION-SW-COMPONENT-TYPE>
          <SHORT-NAME>Widget</SHORT-NAME>
          <PORTS>
            <R-PORT-PROTOTYPE>
              <SHORT-NAME>RPort_Foo</SHORT-NAME>
              <REQUIRED-INTERFACE-TREF DEST="SenderReceiverInterface">/Interfaces/SRI_Foo</REQUIRED-INTERFACE-TREF>
            </R-PORT-PROTOTYPE>
            <P-PORT-PROTOTYPE>
              <SHORT-NAME>PPort_Bar</SHORT-NAME>
              <PROVIDED-INTERFACE-TREF DEST="SenderReceiverInterface">/Interfaces/SRI_Bar</PROVIDED-INTERFACE-TREF>
            </P-PORT-PROTOTYPE>
          </PORTS>
          <INTERNAL-BEHAVIORS>
            <SWC-INTERNAL-BEHAVIOR>
              <SHORT-NAME>Widget_IB</SHORT-NAME>
              <RUNNABLES>
                <RUNNABLE-ENTITY>
                  <SHORT-NAME>Widget_Run</SHORT-NAME>
                  <SYMBOL>Widget_Run_Impl</SYMBOL>
                </RUNNABLE-ENTITY>
                <RUNNABLE-ENTITY>
                  <SHORT-NAME>Widget_Init</SHORT-NAME>
                  <SYMBOL>Widget_Init_Impl</SYMBOL>
                </RUNNABLE-ENTITY>
              </RUNNABLES>
              <TIMING-EVENTS>
                <TIMING-EVENT>
                  <SHORT-NAME>TE_Widget_Run</SHORT-NAME>
                  <START-ON-EVENT-REF DEST="RunnableEntity">/SWC/Widget/Widget_IB/Widget_Run</START-ON-EVENT-REF>
                  <PERIOD>0.02</PERIOD>
                </TIMING-EVENT>
              </TIMING-EVENTS>
            </SWC-INTERNAL-BEHAVIOR>
          </INTERNAL-BEHAVIORS>
        </APPLICATION-SW-COMPONENT-TYPE>
      </ELEMENTS>
    </AR-PACKAGE>
    <AR-PACKAGE>
      <SHORT-NAME>Interfaces</SHORT-NAME>
      <ELEMENTS>
        <SENDER-RECEIVER-INTERFACE>
          <SHORT-NAME>SRI_Foo</SHORT-NAME>
          <DATA-ELEMENTS>
            <VARIABLE-DATA-PROTOTYPE>
              <SHORT-NAME>FooValue</SHORT-NAME>
              <TYPE-TREF DEST="ImplementationDataType">/DataTypes/uint8</TYPE-TREF>
            </VARIABLE-DATA-PROTOTYPE>
          </DATA-ELEMENTS>
        </SENDER-RECEIVER-INTERFACE>
        <SENDER-RECEIVER-INTERFACE>
          <SHORT-NAME>SRI_Bar</SHORT-NAME>
          <DATA-ELEMENTS>
            <VARIABLE-DATA-PROTOTYPE>
              <SHORT-NAME>BarValue</SHORT-NAME>
              <TYPE-TREF DEST="ImplementationDataType">/DataTypes/boolean</TYPE-TREF>
            </VARIABLE-DATA-PROTOTYPE>
            <VARIABLE-DATA-PROTOTYPE>
              <SHORT-NAME>BarState</SHORT-NAME>
              <TYPE-TREF DEST="ImplementationDataType">/DataTypes/MyEnum_T</TYPE-TREF>
            </VARIABLE-DATA-PROTOTYPE>
          </DATA-ELEMENTS>
        </SENDER-RECEIVER-INTERFACE>
      </ELEMENTS>
    </AR-PACKAGE>
  </AR-PACKAGES>
</AUTOSAR>
"""


def test_parse_interfaces():
    interfaces = arxml_swc.parse_interfaces(SAMPLE)
    assert set(interfaces) == {"SRI_Foo", "SRI_Bar"}
    assert [de.name for de in interfaces["SRI_Foo"].data_elements] == ["FooValue"]
    assert interfaces["SRI_Foo"].data_elements[0].type_name == "uint8"
    bar_elements = {de.name: de.type_name for de in interfaces["SRI_Bar"].data_elements}
    assert bar_elements == {"BarValue": "boolean", "BarState": "MyEnum_T"}


def test_parse_swcs_ports():
    swcs = arxml_swc.parse_swcs(SAMPLE)
    assert set(swcs) == {"Widget"}
    widget = swcs["Widget"]
    ports_by_name = {p.name: p for p in widget.ports}
    assert ports_by_name["RPort_Foo"].direction == "R"
    assert ports_by_name["RPort_Foo"].interface_name == "SRI_Foo"
    assert ports_by_name["PPort_Bar"].direction == "P"
    assert ports_by_name["PPort_Bar"].interface_name == "SRI_Bar"


def test_parse_swcs_runnables_and_periods():
    swcs = arxml_swc.parse_swcs(SAMPLE)
    runnables_by_name = {r.name: r for r in swcs["Widget"].runnables}
    assert runnables_by_name["Widget_Run"].symbol == "Widget_Run_Impl"
    assert runnables_by_name["Widget_Run"].period_s == 0.02
    assert runnables_by_name["Widget_Init"].symbol == "Widget_Init_Impl"
    assert runnables_by_name["Widget_Init"].period_s is None  # no TIMING-EVENT references it


def test_parse_real_cruise_control_arxml():
    """Sanity check against the project's own ARXML — not a hand-crafted fixture."""
    import pathlib
    path = (pathlib.Path(__file__).parents[2] / "use_cases" / "cruise_control" /
            "03_arxml" / "CruiseControl_System.arxml")
    text = path.read_text()
    swcs = arxml_swc.parse_swcs(text)
    interfaces = arxml_swc.parse_interfaces(text)
    assert "CC_Controller" in swcs
    assert "SRI_CC_Command" in interfaces
    cc = swcs["CC_Controller"]
    assert any(p.name == "PPort_CC_Command" and p.direction == "P" for p in cc.ports)
    assert any(r.name == "CC_Run" and r.period_s == 0.01 for r in cc.runnables)
