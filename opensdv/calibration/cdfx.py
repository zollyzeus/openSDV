"""CDFX (Calibration Data eXchange Format) save/load — simplified ASAP2/CDFX subset.

CDFX is an XML-based format for exchanging calibration data between tools. This
implementation covers the core use case: scalar and 1D/2D map characteristic values,
with units and descriptions, in a format compatible with real CDFX files.

Format overview (simplified)::

    <?xml version="1.0" encoding="UTF-8"?>
    <CDFX version="2.0">
      <CHARACTERISTIC name="setpoint" type="VALUE" unit="rpm">
        <VALUE>1500.0</VALUE>
      </CHARACTERISTIC>
      <CHARACTERISTIC name="speed_map" type="CURVE" unit="km/h">
        <AXIS index="0">0.0 10.0 20.0 30.0</AXIS>
        <VALUES>0.0 25.0 65.0 90.0</VALUES>
      </CHARACTERISTIC>
    </CDFX>
"""
from __future__ import annotations
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Union
from dataclasses import dataclass, field


@dataclass
class CdfxCharacteristic:
    name: str
    type: str = "VALUE"           # VALUE, CURVE, MAP
    unit: str = ""
    description: str = ""
    value: Optional[float] = None             # for VALUE type
    axis: List[List[float]] = field(default_factory=list)   # axes for CURVE/MAP
    values: List[float] = field(default_factory=list)       # flat values for CURVE/MAP


class CdfxFile:
    """In-memory representation of a CDFX calibration data file."""

    def __init__(self):
        self._chars: Dict[str, CdfxCharacteristic] = {}

    def set_scalar(self, name: str, value: float, unit: str = "", description: str = ""):
        self._chars[name] = CdfxCharacteristic(
            name=name, type="VALUE", unit=unit, description=description, value=value)

    def set_curve(self, name: str, axis: List[float], values: List[float],
                  unit: str = "", description: str = ""):
        self._chars[name] = CdfxCharacteristic(
            name=name, type="CURVE", unit=unit, description=description,
            axis=[list(axis)], values=list(values))

    def set_map(self, name: str, x_axis: List[float], y_axis: List[float],
                values: List[float], unit: str = "", description: str = ""):
        """values is row-major: len(y_axis) rows of len(x_axis) columns."""
        self._chars[name] = CdfxCharacteristic(
            name=name, type="MAP", unit=unit, description=description,
            axis=[list(x_axis), list(y_axis)], values=list(values))

    def get(self, name: str) -> Optional[CdfxCharacteristic]:
        return self._chars.get(name)

    def names(self) -> List[str]:
        return list(self._chars.keys())

    def scalar_value(self, name: str) -> Optional[float]:
        c = self._chars.get(name)
        return c.value if c and c.type == "VALUE" else None

    def to_xml_string(self) -> str:
        root = ET.Element("CDFX", version="2.0")
        for c in self._chars.values():
            el = ET.SubElement(root, "CHARACTERISTIC", name=c.name, type=c.type)
            if c.unit:
                el.set("unit", c.unit)
            if c.description:
                el.set("description", c.description)
            if c.type == "VALUE":
                v = ET.SubElement(el, "VALUE")
                v.text = str(c.value)
            elif c.type in ("CURVE", "MAP"):
                for i, ax in enumerate(c.axis):
                    a = ET.SubElement(el, "AXIS", index=str(i))
                    a.text = " ".join(str(x) for x in ax)
                vals = ET.SubElement(el, "VALUES")
                vals.text = " ".join(str(v) for v in c.values)
        ET.indent(root, space="  ")
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")

    @classmethod
    def from_xml_string(cls, xml_text: str) -> "CdfxFile":
        f = cls()
        root = ET.fromstring(xml_text)
        for el in root.findall("CHARACTERISTIC"):
            name = el.get("name", "")
            ctype = el.get("type", "VALUE")
            unit = el.get("unit", "")
            desc = el.get("description", "")
            if ctype == "VALUE":
                v_el = el.find("VALUE")
                value = float(v_el.text) if v_el is not None else 0.0
                f.set_scalar(name, value, unit, desc)
            elif ctype in ("CURVE", "MAP"):
                axes = []
                for a_el in sorted(el.findall("AXIS"), key=lambda x: int(x.get("index", 0))):
                    axes.append([float(x) for x in a_el.text.split()] if a_el.text else [])
                v_el = el.find("VALUES")
                values = [float(x) for x in v_el.text.split()] if v_el is not None else []
                if ctype == "CURVE":
                    f.set_curve(name, axes[0] if axes else [], values, unit, desc)
                else:
                    x_ax = axes[0] if len(axes) > 0 else []
                    y_ax = axes[1] if len(axes) > 1 else []
                    f.set_map(name, x_ax, y_ax, values, unit, desc)
        return f


def save_cdfx(cdfx_file: CdfxFile, path: str):
    """Write a CdfxFile to a CDFX XML file at path."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(cdfx_file.to_xml_string())


def load_cdfx(path: str) -> CdfxFile:
    """Load a CDFX XML file from path and return a CdfxFile."""
    with open(path, "r", encoding="utf-8") as fh:
        return CdfxFile.from_xml_string(fh.read())
