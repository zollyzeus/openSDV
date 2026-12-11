"""ASAP2 (A2L) subset: MEASUREMENT, CHARACTERISTIC, COMPU_METHOD, AXIS_DESCR, MAP blocks.

    /begin MEASUREMENT tick_count "" UBYTE ... ECU_ADDRESS 0x40080110 ... /end MEASUREMENT
    /begin CHARACTERISTIC setpoint "" VALUE 0x4008010C record_layout ... /end CHARACTERISTIC
    /begin COMPU_METHOD RPM_method "" LINEAR "" "rpm"  COEFFS 0 0.1 0 0 0 1  /end COMPU_METHOD

Types: UBYTE SBYTE UWORD SWORD ULONG SLONG FLOAT32_IEEE. COMPU_METHOD subtypes: IDENTICAL, LINEAR,
RAT_FUNC, TAB_INTP, TAB_NOINTP, TAB_VERB. CHARACTERISTIC subtypes: VALUE (scalar), CURVE (1D map),
MAP (2D map).

COMPU_VTAB blocks map integer inputs to string labels (TAB_VERB):
    /begin COMPU_VTAB gear_map "" TAB_VERB 3
        0 "Park"
        1 "Drive"
        2 "Reverse"
    /end COMPU_VTAB
"""
import re

TYPES = {"UBYTE": "u8", "SBYTE": "i8", "UWORD": "u16", "SWORD": "i16", "ULONG": "u32", "SLONG": "i32",
         "FLOAT32_IEEE": "f32"}

# --- COMPU_METHOD helpers -----------------------------------------------------

def _parse_compu_methods(text):
    """Return {name: compu_method_dict} from all /begin COMPU_METHOD blocks."""
    methods = {}
    for m in re.finditer(r"/begin\s+COMPU_METHOD\s+(\w+)(.*?)/end\s+COMPU_METHOD", text, flags=re.S):
        name, body = m.group(1), m.group(2)
        # Conversion type: second token after name (quoted description follows name)
        ct_m = re.search(r'"[^"]*"\s+(\w+)', body)
        if not ct_m:
            continue
        conv_type = ct_m.group(1)
        cm = {"name": name, "conv_type": conv_type, "unit": ""}
        unit_m = re.search(r'PHYS_UNIT\s+"([^"]*)"', body)
        if unit_m:
            cm["unit"] = unit_m.group(1)
        if conv_type == "LINEAR":
            # COEFFS a b (physical = a + b*internal)
            c = re.search(r"\bCOEFFS\s+([\d.eE+\-]+)\s+([\d.eE+\-]+)", body)
            if c:
                cm["a"], cm["b"] = float(c.group(1)), float(c.group(2))
        elif conv_type == "RAT_FUNC":
            # COEFFS a0 a1 a2 b0 b1 b2: physical = (a0+a1*x+a2*x²)/(b0+b1*x+b2*x²)
            c = re.search(r"\bCOEFFS\s+([\d.eE+\-]+)\s+([\d.eE+\-]+)\s+([\d.eE+\-]+)"
                          r"\s+([\d.eE+\-]+)\s+([\d.eE+\-]+)\s+([\d.eE+\-]+)", body)
            if c:
                cm["coeffs"] = [float(c.group(i)) for i in range(1, 7)]
        elif conv_type in ("TAB_INTP", "TAB_NOINTP", "TAB_VERB"):
            ref_m = re.search(r"\bCOMPU_TAB_REF\s+(\w+)", body)
            if ref_m:
                cm["tab_ref"] = ref_m.group(1)
        methods[name] = cm
    return methods


def _parse_compu_tabs(text):
    """Return {name: [(in_val, out_val), ...]} from all /begin COMPU_TAB blocks."""
    tabs = {}
    for m in re.finditer(r"/begin\s+COMPU_TAB\s+(\w+)(.*?)/end\s+COMPU_TAB", text, flags=re.S):
        name, body = m.group(1), m.group(2)
        pairs = re.findall(r"([\d.eE+\-]+)\s+([\d.eE+\-]+)", body)
        if pairs:
            tabs[name] = [(float(a), float(b)) for a, b in pairs]
    return tabs


def _parse_compu_vtabs(text):
    """Return {name: {int_key: label_str}} from all /begin COMPU_VTAB blocks (TAB_VERB)."""
    vtabs = {}
    for m in re.finditer(r"/begin\s+COMPU_VTAB\s+(\w+)(.*?)/end\s+COMPU_VTAB", text, flags=re.S):
        name, body = m.group(1), m.group(2)
        pairs = re.findall(r"([\d.eE+\-]+)\s+\"([^\"]*?)\"", body)
        if pairs:
            vtabs[name] = {int(float(k)): v for k, v in pairs}
    return vtabs


def to_physical(value: float, cm: dict, tabs: dict = None, vtabs: dict = None):
    """Convert an internal (raw) value to physical using a parsed COMPU_METHOD dict.

    Returns a float for numeric conversions (IDENTICAL, LINEAR, RAT_FUNC, TAB_INTP/NOINTP)
    or a str for TAB_VERB label lookups.
    """
    ct = cm.get("conv_type", "IDENTICAL")
    if ct == "IDENTICAL":
        return value
    if ct == "LINEAR":
        return cm.get("a", 0.0) + cm.get("b", 1.0) * value
    if ct == "RAT_FUNC":
        c = cm.get("coeffs", [0, 0, 0, 1, 0, 0])
        x = value
        num = c[0] + c[1] * x + c[2] * x * x
        den = c[3] + c[4] * x + c[5] * x * x
        return num / den if den else float("nan")
    if ct in ("TAB_INTP", "TAB_NOINTP") and tabs:
        ref = cm.get("tab_ref")
        pairs = tabs.get(ref, [])
        if pairs:
            pairs = sorted(pairs, key=lambda p: p[0])
            if value <= pairs[0][0]:
                return pairs[0][1]
            if value >= pairs[-1][0]:
                return pairs[-1][1]
            for i in range(len(pairs) - 1):
                x0, y0 = pairs[i]
                x1, y1 = pairs[i + 1]
                if x0 <= value <= x1:
                    if ct == "TAB_INTP":
                        t = (value - x0) / (x1 - x0)
                        return y0 + t * (y1 - y0)
                    return y0
    if ct == "TAB_VERB" and vtabs:
        ref = cm.get("tab_ref")
        mapping = vtabs.get(ref, {})
        key = int(value)
        return mapping.get(key, str(key))
    return value


def to_internal(value: float, cm: dict) -> float:
    """Convert a physical value to internal (raw) using a parsed COMPU_METHOD dict."""
    ct = cm.get("conv_type", "IDENTICAL")
    if ct == "IDENTICAL":
        return value
    if ct == "LINEAR":
        b = cm.get("b", 1.0)
        a = cm.get("a", 0.0)
        return (value - a) / b if b else float("nan")
    if ct == "RAT_FUNC":
        # Numerical inversion for RAT_FUNC: not analytically invertible in general
        # Use Newton's method with 20 iterations
        c = cm.get("coeffs", [0, 0, 0, 1, 0, 0])
        x = value
        for _ in range(20):
            num = c[0] + c[1] * x + c[2] * x * x
            den = c[3] + c[4] * x + c[5] * x * x
            if not den:
                break
            fx = num / den - value
            # derivative via quotient rule
            dnum = c[1] + 2 * c[2] * x
            dden = c[4] + 2 * c[5] * x
            dfx = (dnum * den - num * dden) / (den * den)
            if abs(dfx) < 1e-15:
                break
            x -= fx / dfx
        return x
    return value


# --- record layouts, axis descriptions, map characteristics -------------------

def _parse_record_layouts(text):
    """Return {layout_name: dtype_string} from all /begin RECORD_LAYOUT blocks."""
    layouts = {}
    for m in re.finditer(r"/begin\s+RECORD_LAYOUT\s+(\w+)(.*?)/end\s+RECORD_LAYOUT", text, flags=re.S):
        name, body = m.group(1), m.group(2)
        fnc = re.search(r"\bFNC_VALUES\s+\d+\s+(\w+)", body)
        if fnc and fnc.group(1) in TYPES:
            layouts[name] = fnc.group(1)
    return layouts


def _parse_axis_pts(text):
    """Return {name: {"address", "size", "dtype"}} for AXIS_PTS blocks (shared axis objects)."""
    axes = {}
    for m in re.finditer(r"/begin\s+AXIS_PTS\s+(\w+)(.*?)/end\s+AXIS_PTS", text, flags=re.S):
        name, body = m.group(1), m.group(2)
        a = re.search(r'(0x[0-9A-Fa-f]+|\d+)', body)
        address = int(a.group(1), 0) if a else None
        t = re.search(r"\bDATATYPE\s+(\w+)", body)
        dtype = TYPES.get(t.group(1)) if t else None
        s = re.search(r"\bMAX_AXIS_POINTS\s+(\d+)", body)
        size = int(s.group(1)) if s else None
        if address is not None:
            axes[name] = {"address": address, "dtype": dtype or "u8", "size": size}
    return axes


def parse(text):
    variables, _ = parse_with_skips(text)
    return variables


def parse_full(text):
    """Parse A2L and return (variables, compu_methods, compu_tabs, axis_pts, compu_vtabs).

    variables follows the same format as parse(); compu_methods is {name: cm_dict};
    compu_tabs is {name: [(in, out), ...]}; axis_pts is {name: axis_dict};
    compu_vtabs is {name: {int_key: label_str}} for TAB_VERB lookup tables.
    Each variable dict gains a "compu_method" key with the name of its COMPU_METHOD (or "").
    """
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    compu_methods = _parse_compu_methods(text)
    compu_tabs = _parse_compu_tabs(text)
    compu_vtabs = _parse_compu_vtabs(text)
    axis_pts = _parse_axis_pts(text)
    variables, _ = parse_with_skips(text, compu_methods=compu_methods)
    return variables, compu_methods, compu_tabs, axis_pts, compu_vtabs


def _parse_typedef_characteristics(text):
    """Return {name: template_dict} from all /begin TYPEDEF_CHARACTERISTIC blocks.

    A TYPEDEF_CHARACTERISTIC is a named schema (dtype, compu_method) used by INSTANCE blocks.
    It has no address of its own; each INSTANCE supplies the address.
    """
    typedefs = {}
    layouts = _parse_record_layouts(text)
    for m in re.finditer(r"/begin\s+TYPEDEF_CHARACTERISTIC\s+(\w+)(.*?)/end\s+TYPEDEF_CHARACTERISTIC",
                         text, flags=re.S):
        name, body = m.group(1), m.group(2)
        char_subtype = "VALUE"
        st = re.search(r'"\s*(\w+)', body)
        if st:
            char_subtype = st.group(1)
        dtype = None
        layout_m = re.search(r'(?:VALUE|CURVE|MAP|ASCII)\s+(0x[0-9A-Fa-f]+|\d+)?\s*(\w+)', body)
        if layout_m:
            dtype = layouts.get(layout_m.group(2))
        dt = re.search(r"\bDATATYPE\s+(\w+)", body)
        if dt:
            dtype = dt.group(1)
        unit_m = re.search(r'PHYS_UNIT\s+"([^"]*)"', body)
        unit = unit_m.group(1) if unit_m else ""
        cm_m = re.search(r'\bCOMPU_METHOD\s+(\w+)', body)
        cm_name = cm_m.group(1) if cm_m else ""
        desc_m = re.search(r'"([^"]*)"', body)
        description = desc_m.group(1) if desc_m else ""
        typedefs[name] = {"dtype": dtype, "char_subtype": char_subtype, "unit": unit,
                          "compu_method": cm_name, "description": description}
    return typedefs


def _parse_instances(text, typedefs, compu_methods):
    """Resolve /begin INSTANCE blocks using the TYPEDEF_CHARACTERISTIC templates.

    Each INSTANCE references a typedef by name and supplies its own ECU_ADDRESS,
    producing a CHARACTERISTIC entry in the variable table.
    """
    variables = {}
    for m in re.finditer(r"/begin\s+INSTANCE\s+(\w+)(.*?)/end\s+INSTANCE", text, flags=re.S):
        inst_name, body = m.group(1), m.group(2)
        # Second token after name is the TYPEDEF_CHARACTERISTIC reference
        tref_m = re.search(r'"[^"]*"\s+(\w+)', body)
        if not tref_m:
            continue
        tref = tref_m.group(1)
        tmpl = typedefs.get(tref)
        if tmpl is None:
            continue
        a = re.search(r'(0x[0-9A-Fa-f]+|\d+)', body)
        if not a:
            continue
        address = int(a.group(1), 0)
        dtype = tmpl["dtype"]
        if dtype not in TYPES:
            continue
        variables[inst_name] = {
            "kind": "CHARACTERISTIC", "address": address, "type": TYPES[dtype],
            "a2l_type": dtype, "description": tmpl["description"], "unit": tmpl["unit"],
            "compu_method": tmpl["compu_method"], "char_subtype": tmpl["char_subtype"],
            "typedef_ref": tref,
        }
    return variables


def parse_with_skips(text, compu_methods=None):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    if compu_methods is None:
        compu_methods = _parse_compu_methods(text)
    layouts = _parse_record_layouts(text)
    variables = {}
    skipped = 0
    blocks = list(re.finditer(
        r"/begin\s+(MEASUREMENT|CHARACTERISTIC)\s+(\w+)(.*?)/end\s+\1", text, flags=re.S))
    for m in blocks:
        kind, name, body = m.group(1), m.group(2), m.group(3)
        dtype = None
        address = None
        char_subtype = "VALUE"
        if kind == "MEASUREMENT":
            t = re.search(r'"[^"]*"\s+(\w+)', body)
            dtype = t.group(1) if t else None
            a = re.search(r"ECU_ADDRESS\s+(0x[0-9A-Fa-f]+|\d+)", body)
            address = int(a.group(1), 0) if a else None
        else:
            # Subtype: VALUE, CURVE, MAP, ASCII, etc.
            st = re.search(r'"\s+(\w+)\s+(0x[0-9A-Fa-f]+|\d+)', body)
            if st:
                char_subtype = st.group(1)
            # Address and optional layout reference: VALUE <addr> <layout_name> ...
            t = re.search(r'(?:VALUE|CURVE|MAP|ASCII)\s+(0x[0-9A-Fa-f]+|\d+)\s+(\w+)', body)
            if t:
                address = int(t.group(1), 0)
                layout_name = t.group(2)
                dtype = layouts.get(layout_name)
            else:
                t2 = re.search(r'(?:VALUE|CURVE|MAP|ASCII)\s+(0x[0-9A-Fa-f]+|\d+)', body)
                address = int(t2.group(1), 0) if t2 else None
            # Inline DATATYPE keyword overrides RECORD_LAYOUT (used in test fixtures and simple files)
            dt = re.search(r"\bDATATYPE\s+(\w+)", body)
            if dt:
                dtype = dt.group(1)
        if address is None or dtype not in TYPES:
            skipped += 1
            continue
        # Extract description string (first quoted string in block after the name)
        desc_m = re.search(r'"([^"]*)"', body)
        description = desc_m.group(1) if desc_m else ""
        # Extract physical unit
        unit_m = re.search(r'PHYS_UNIT\s+"([^"]*)"', body)
        unit = unit_m.group(1) if unit_m else ""
        # Extract COMPU_METHOD reference
        cm_ref_m = re.search(r'\bCOMPU_METHOD\s+(\w+)', body)
        cm_name = cm_ref_m.group(1) if cm_ref_m else ""
        variables[name] = {
            "kind": kind, "address": address, "type": TYPES[dtype], "a2l_type": dtype,
            "description": description, "unit": unit,
            "compu_method": cm_name,
            "char_subtype": char_subtype if kind == "CHARACTERISTIC" else "",
        }
    # Resolve TYPEDEF_CHARACTERISTIC / INSTANCE blocks
    typedefs = _parse_typedef_characteristics(text)
    if typedefs:
        instances = _parse_instances(text, typedefs, compu_methods)
        for n, v in instances.items():
            if n not in variables:
                variables[n] = v
    return variables, skipped
