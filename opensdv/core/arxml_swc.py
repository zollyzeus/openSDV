"""AUTOSAR ARXML subset: APPLICATION-SW-COMPONENT-TYPE ports/runnables and
SENDER-RECEIVER-INTERFACE data elements -> the shape opensdv/codegen/rte_gen.py needs to
generate RTE port-access stubs (Rte_Read_*/Rte_Write_*).

This is deliberately narrow, same spirit as opensdv/core/arxml.py (the communication-matrix
parser): namespace-agnostic element matching, no schema validation, not a full AUTOSAR tool.
Supported elements:
  APPLICATION-SW-COMPONENT-TYPE (SHORT-NAME, PORTS > P-PORT-PROTOTYPE/R-PORT-PROTOTYPE,
    INTERNAL-BEHAVIORS > SWC-INTERNAL-BEHAVIOR > RUNNABLES > RUNNABLE-ENTITY)
  P-PORT-PROTOTYPE / R-PORT-PROTOTYPE (SHORT-NAME, PROVIDED-INTERFACE-TREF /
    REQUIRED-INTERFACE-TREF -> interface short name)
  SENDER-RECEIVER-INTERFACE (SHORT-NAME, DATA-ELEMENTS > VARIABLE-DATA-PROTOTYPE with
    TYPE-TREF -> implementation data type short name)
  RUNNABLE-ENTITY (SHORT-NAME, SYMBOL); its period comes from a sibling TIMING-EVENT whose
    START-ON-EVENT-REF names this runnable (None if none references it — event/init runnables)
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _short_name(el):
    for child in el:
        if _local(child.tag) == "SHORT-NAME" and child.text:
            return child.text.strip()
    return None


def _ref_last_segment(el, tag):
    """The last '/'-separated segment of a <TAG>path/to/Name</TAG> child's text."""
    for child in el:
        if _local(child.tag) == tag and child.text:
            return child.text.strip().rsplit("/", 1)[-1]
    return None


@dataclass
class DataElement:
    name: str
    type_name: str


@dataclass
class Interface:
    name: str
    data_elements: list = field(default_factory=list)


@dataclass
class Port:
    name: str
    direction: str   # "P" (provided, this SWC writes) or "R" (required, this SWC reads)
    interface_name: str


@dataclass
class Runnable:
    name: str
    symbol: str
    period_s: float = None


@dataclass
class Swc:
    name: str
    ports: list = field(default_factory=list)
    runnables: list = field(default_factory=list)


def parse_interfaces(text):
    """Returns {interface_short_name: Interface}."""
    root = ET.fromstring(text)
    interfaces = {}
    for el in root.iter():
        if _local(el.tag) != "SENDER-RECEIVER-INTERFACE":
            continue
        name = _short_name(el)
        data_elements = []
        for de_container in el:
            if _local(de_container.tag) != "DATA-ELEMENTS":
                continue
            for vdp in de_container:
                if _local(vdp.tag) != "VARIABLE-DATA-PROTOTYPE":
                    continue
                de_name = _short_name(vdp)
                type_name = _ref_last_segment(vdp, "TYPE-TREF")
                data_elements.append(DataElement(name=de_name, type_name=type_name))
        interfaces[name] = Interface(name=name, data_elements=data_elements)
    return interfaces


def _parse_ports(swc_el):
    ports = []
    for container in swc_el:
        if _local(container.tag) != "PORTS":
            continue
        for port_el in container:
            tag = _local(port_el.tag)
            if tag == "P-PORT-PROTOTYPE":
                ports.append(Port(name=_short_name(port_el), direction="P",
                                   interface_name=_ref_last_segment(port_el, "PROVIDED-INTERFACE-TREF")))
            elif tag == "R-PORT-PROTOTYPE":
                ports.append(Port(name=_short_name(port_el), direction="R",
                                   interface_name=_ref_last_segment(port_el, "REQUIRED-INTERFACE-TREF")))
    return ports


def _parse_runnables(swc_el, swc_name):
    runnables = {}
    periods_by_runnable = {}
    for ib_container in swc_el:
        if _local(ib_container.tag) != "INTERNAL-BEHAVIORS":
            continue
        for ib in ib_container:
            if _local(ib.tag) != "SWC-INTERNAL-BEHAVIOR":
                continue
            for section in ib:
                if _local(section.tag) == "RUNNABLES":
                    for r_el in section:
                        if _local(r_el.tag) != "RUNNABLE-ENTITY":
                            continue
                        r_name = _short_name(r_el)
                        symbol = None
                        for child in r_el:
                            if _local(child.tag) == "SYMBOL" and child.text:
                                symbol = child.text.strip()
                        runnables[r_name] = Runnable(name=r_name, symbol=symbol or r_name)
                elif _local(section.tag) in ("TIMING-EVENTS", "EVENTS"):   # EVENTS: R4.x generic container
                    for te_el in section:
                        if _local(te_el.tag) != "TIMING-EVENT":
                            continue
                        ref = None
                        period = None
                        for child in te_el:
                            if _local(child.tag) == "START-ON-EVENT-REF" and child.text:
                                ref = child.text.strip().rsplit("/", 1)[-1]
                            elif _local(child.tag) == "PERIOD" and child.text:
                                period = float(child.text.strip())
                        if ref is not None:
                            periods_by_runnable[ref] = period
    for name, period in periods_by_runnable.items():
        if name in runnables:
            runnables[name].period_s = period
    return list(runnables.values())


def parse_swcs(text):
    """Returns {swc_short_name: Swc}."""
    root = ET.fromstring(text)
    swcs = {}
    for el in root.iter():
        if _local(el.tag) != "APPLICATION-SW-COMPONENT-TYPE":
            continue
        name = _short_name(el)
        swcs[name] = Swc(name=name, ports=_parse_ports(el), runnables=_parse_runnables(el, name))
    return swcs
