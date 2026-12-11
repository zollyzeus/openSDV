"""ODX (ASAM MCD-2 D) subset: diagnostic services from a PDX or .odx-d file, encoded to raw UDS bytes.

Sample used for the tests: `opensdv/samples/odx/somersault.pdx`, the example PDX from mercedes-benz/odxtools
(MIT licensed, MBition GmbH). A PDX is a ZIP archive; this module reads its `.odx-d` layer files.

Covered:
  - DIAG-LAYER-CONTAINER with PROTOCOL, FUNCTIONAL-GROUP, BASE-VARIANT and ECU-VARIANT layers. Services
    are collected from all layers and resolved by ID across files (ID-REF). for_variant() walks the full
    ancestor chain (ECU-VARIANT → BASE-VARIANT → FUNCTIONAL-GROUP → PROTOCOL), so multi-level inheritance
    works correctly; NOT-INHERITED-DIAG-COMMS exclusions apply per link.
  - COMPARAM definitions from .odx-cs files: name, PARAM-CLASS and PHYSICAL-DEFAULT-VALUE, stored in
    `comparams` on the OdxDatabase.
  - DIAG-SERVICE: SHORT-NAME, SEMANTIC, REQUEST-REF, POS-RESPONSE-REFS, NEG-RESPONSE-REFS.
  - REQUEST / POS-RESPONSE / NEG-RESPONSE PARAMs of xsi:type CODED-CONST, VALUE and MATCHING-REQUEST-PARAM.
    BYTE-POSITION and BIT-POSITION are both read; sub-byte params (nibbles, flags) are extracted with
    Intel/LSB-first bit ordering via _read_bits().
  - DATA-OBJECT-PROP with STANDARD-LENGTH-TYPE of A_UINT32, A_INT32 or A_FLOAT32, and COMPU-METHOD
    IDENTICAL, TEXTTABLE (for example boolean true/false) or LINEAR (COMPU-RATIONAL-COEFFS). The UNIT-REF
    display name is kept. This is the same idea as a2l.py's typed MEASUREMENT/CHARACTERISTIC entries: a
    data type and scaling for each value. A2L's COMPU_METHOD is not read there, and ODX's LINEAR is read
    only in this module.

Also covered (added after the initial release):
  - TABLE-KEY and TABLE-STRUCT response params; NRC-CONST params in NEG-RESPONSE.
  - Bit-level params: BIT-POSITION in REQUEST/RESPONSE params, Intel/LSB-first extraction via _read_bits().
  - DIAG-TROUBLE-CODEs in `OdxDatabase.dtcs`.
  - LENGTH-KEY / PARAM-LENGTH-INFO-TYPE variable-length parameter pairs.
  - STATE-CHARTs and StateMachine (PRE-CONDITION-STATE-REFS, GET/POST /odx/<id>/state).
  - ECU-MEM memory segments (MEM-SEGMENT with BASE-ADDRESS and SIZE) in `OdxDatabase.ecu_mems`.
  - END-OF-PDU-FIELD / DYNAMIC params: absorb remaining bytes on encode/decode; no DOP required.
  - MIN-MAX-LENGTH-TYPE DOPs: variable-length field with min/max byte bounds.
  - PHYS-CONST params: fixed physical constant encoded through a DOP; caller cannot override.
  - COMPU-METHOD SCALE-LINEAR (piecewise linear), BITFIELD-TEXTTABLE (bitmask→text labels),
    and TAB-NOINTP (exact lookup table). SYSTEM params are silently skipped (no effect on encodability).

Not covered (silently absent from the result, or counted in `skipped`):
  - COMPARAM-SPEC (.odx-c): prot-stack / comparam-ref wiring is not followed; only COMPARAM definitions
    from .odx-cs files are parsed (see `comparams`).
  - CDD (Complex Data Definition format), audiences, functional classes, and STATE-TRANSITION actions.
  - The remaining COMPU categories (RAT-FUNC, FORMULA, TAB-INTP, BITFIELD with MASK elements) and DOP types
    other than STANDARD-LENGTH-TYPE and MIN-MAX-LENGTH-TYPE. A service whose request uses an unsupported
    DOP kind is returned with `encodable=False`.

The parser is namespace-agnostic (the same technique core/arxml.py uses) and skips what it cannot read,
counting it rather than failing.
"""
import io
import math
import struct
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

from opensdv.protocols.uds import NRC

MAX_MEMBER_BYTES = 32 * 1024 * 1024  # refuse to read oversized ODX members out of a PDX

_ODX_FILE_SUFFIX = ".odx-d"


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _xsi_type(el):
    for key, value in el.attrib.items():
        if _local(key) == "type":
            return value
    return None


def _child(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _text(el, *path):
    cur = el
    for name in path:
        cur = _child(cur, name) if cur is not None else None
    if cur is None or cur.text is None:
        return None
    return cur.text.strip()


def _int(text):
    return int(text, 0)


@dataclass
class Unit:
    name: str
    display: str


@dataclass
class Dtc:
    """A DIAG-TROUBLE-CODE: short name, numeric code, optional display code (e.g. "P0100"), and description."""
    name: str
    code: int                   # TROUBLE-CODE numeric value
    display: str = None         # DISPLAY-TROUBLE-CODE text, e.g. "P0100"
    description: str = None     # TEXT content

    def summary(self):
        return {"name": self.name, "code": self.code,
                "display": self.display, "description": self.description}


@dataclass
class MemSegment:
    """A MEM-SEGMENT inside an ECU-MEM: a contiguous region of the ECU's memory used for programming."""
    name: str
    base_address: int   # BASE-ADDRESS, e.g. 0x08000000
    size: int           # SIZE in bytes

    def summary(self):
        return {"name": self.name,
                "base_address": f"0x{self.base_address:08X}", "size": self.size}


@dataclass
class EcuMem:
    """An ECU-MEM element: describes the ECU's memory layout for flash programming."""
    name: str
    segments: list = field(default_factory=list)   # list[MemSegment]

    def summary(self):
        return {"name": self.name, "segments": [s.summary() for s in self.segments]}


@dataclass
class Dop:
    """A DATA-OBJECT-PROP we can encode and decode.

    `kind`: IDENTICAL, TEXTTABLE, LINEAR, SCALE-LINEAR, BITFIELD-TEXTTABLE, TAB-NOINTP,
            PARAM-LENGTH-INFO, MIN-MAX-LENGTH.
    """
    name: str
    base_type: str            # A_UINT32, A_INT32 or A_FLOAT32 (empty for variable-length kinds)
    bits: int                 # 0 for variable-length kinds (PARAM-LENGTH-INFO, MIN-MAX-LENGTH)
    kind: str
    texts: dict = field(default_factory=dict)   # TEXTTABLE / TAB-NOINTP: internal int -> physical value
    coeffs: tuple = (0.0, 1.0, 1.0)              # LINEAR: (numerator offset, numerator factor, denominator)
    scales: list = field(default_factory=list)    # SCALE-LINEAR: [(lo, hi, c0, c1, den), ...]
                                                  # BITFIELD-TEXTTABLE: [(mask, expected, vt), ...]
    unit: str = None
    length_key_ref: str = None  # PARAM-LENGTH-INFO: ID of the LENGTH-KEY PARAM that carries the bit count
    min_len: int = 0            # MIN-MAX-LENGTH: minimum byte count
    max_len: int = None         # MIN-MAX-LENGTH: maximum byte count (None = unlimited / END-OF-PDU)


@dataclass
class Param:
    name: str
    kind: str                 # CODED-CONST, VALUE, MATCHING-REQUEST-PARAM, TABLE-KEY, TABLE-STRUCT, LENGTH-KEY, END-OF-PDU-FIELD, PHYS-CONST, DYNAMIC
    byte_pos: int
    bits: int = None          # width of this parameter's bytes, when known
    coded: int = None         # CODED-CONST value
    dop: Dop = None           # VALUE/LENGTH-KEY: the DOP that encodes the physical/length value
    default: str = None       # VALUE: PHYSICAL-DEFAULT-VALUE, as written in the file
    request_byte_pos: int = None  # MATCHING-REQUEST-PARAM: the request byte this echoes
    table_id: str = None          # TABLE-KEY: ID of the TABLE element
    table_key_ref: str = None     # TABLE-STRUCT: ID of the TABLE-KEY PARAM element that holds the key
    nrc_values: list = None       # NRC-CONST: allowed NRC byte values; empty list means any value
    bit_offset: int = 0           # BIT-POSITION within the byte (0 = LSB); 0 for byte-aligned params
    length_key_id: str = None     # LENGTH-KEY: the <ID> text of this param (referenced by PARAM-LENGTH-INFO DOPs)


@dataclass
class Response:
    """A POS-RESPONSE or NEG-RESPONSE definition: its parameters, in byte order.

    `complete` is False when the definition has a parameter type this module does not read (for example
    NRC-CONST). Such a definition never matches, so a response is not decoded against a partial picture.
    """
    name: str
    params: list
    complete: bool = True


@dataclass
class StateChart:
    """A STATE-CHART parsed from ODX: its states and the state the machine starts in."""
    name: str
    id: str
    start_state: str                    # SHORT-NAME of the initial state
    states: dict = field(default_factory=dict)     # short_name -> state_id
    state_by_id: dict = field(default_factory=dict)  # state_id -> short_name


@dataclass
class Service:
    name: str
    id: str
    semantic: str
    long_name: str
    request: list            # list of Param
    pos_responses: list      # list of Response
    neg_responses: list      # list of Response
    encodable: bool = True
    note: str = None
    allowed_state_ids: set = field(default_factory=set)  # state IDs from PRE-CONDITION-STATE-REFS

    @property
    def sid(self):
        """The service identifier byte, if the request starts with a CODED-CONST at byte 0."""
        first = self.request[0] if self.request else None
        if first and first.kind == "CODED-CONST" and first.byte_pos == 0:
            return first.coded
        return None

    def summary(self):
        return {"name": self.name, "id": self.id, "semantic": self.semantic, "encodable": self.encodable,
                "sid": None if self.sid is None else f"0x{self.sid:02X}",
                "params": [{"name": p.name, "kind": p.kind, "byte_pos": p.byte_pos,
                            "dop": p.dop.name if p.dop else None} for p in self.request],
                "note": self.note,
                "allowed_states": sorted(self.allowed_state_ids) if self.allowed_state_ids else []}


@dataclass
class OdxDatabase:
    services: dict = field(default_factory=dict)      # name -> Service
    dops: dict = field(default_factory=dict)          # DOP id -> Dop (only the ones we can encode)
    skipped: Counter = field(default_factory=Counter) # what was not read, by reason
    unread_files: list = field(default_factory=list)  # PDX members we do not read (odx-c prot-stack, ...)
    layers: list = field(default_factory=list)        # names of the DIAG-LAYER-CONTAINER layers read
    comparams: dict = field(default_factory=dict)     # name -> {"name", "param_class", "default", "subset"}
    tables: dict = field(default_factory=dict)        # table id -> {"key_bits": int, "rows": {key_int: struct_or_dop_id}}
    structures: dict = field(default_factory=dict)    # structure id -> list[Param]
    dtcs: dict = field(default_factory=dict)          # name -> Dtc
    state_charts: dict = field(default_factory=dict)  # name -> StateChart
    ecu_mems: dict = field(default_factory=dict)      # name -> EcuMem

    def service(self, name):
        if name not in self.services:
            raise KeyError(f"no ODX service named {name!r}")
        return self.services[name]

    def summary(self):
        return {"services": len(self.services),
                "encodable_services": sum(1 for s in self.services.values() if s.encodable),
                "dops": len(self.dops), "layers": list(self.layers),
                "comparams": len(self.comparams), "dtcs": len(self.dtcs),
                "state_charts": len(self.state_charts), "ecu_mems": len(self.ecu_mems),
                "skipped": dict(self.skipped), "unread_files": list(self.unread_files)}

    @property
    def variants(self):
        """List of dicts describing each parsed ECU variant (BASE-VARIANT or ECU-VARIANT)."""
        specs = getattr(self, "_variant_specs", {})
        return [{"name": v.name, "id": v.id, "layer_type": v.layer_type,
                 "parent": v.parent_id, "own_services": list(v.own_services),
                 "excluded_services": list(v.excluded_services)} for v in specs.values()]

    def comparams_for_variant(self, variant_name):
        """Return comparams effective for this variant, merging the BFS ancestor chain.

        Child-defined COMPARAM-REFS override the same entry from parent layers. Each entry in the
        returned dict is the global comparam dict augmented with a "value" key that holds the
        variant-specific override (or falls back to the global "default").
        """
        specs = getattr(self, "_variant_specs", {})
        spec = specs.get(variant_name)
        if spec is None:
            raise KeyError(f"no ECU variant named {variant_name!r}")
        merged = {}   # qualified_id -> override value (child wins over parent)
        visited = set()
        queue = [(spec, set())]
        while queue:
            current, excl = queue.pop(0)
            if current.name in visited:
                continue
            visited.add(current.name)
            for qid, val in current.comparam_refs.items():
                if qid not in merged:
                    merged[qid] = val
            if current.parent_id is not None:
                parent = next((v for v in specs.values() if v.id == current.parent_id), None)
                if parent is not None and parent.name not in visited:
                    queue.append((parent, excl | set(current.excluded_services)))
        result = {}
        for qid, val in merged.items():
            cp_name = qid.rsplit(".", 1)[-1]
            base = self.comparams.get(cp_name)
            if base:
                entry = dict(base)
                entry["value"] = val if val is not None else base.get("default")
                result[cp_name] = entry
            else:
                result[cp_name] = {"name": cp_name, "param_class": "", "default": None,
                                    "subset": None, "value": val}
        return result

    def for_variant(self, name):
        """Return a new OdxDatabase with only the services that belong to the named ECU variant.

        Walks the full ancestor chain (ECU-VARIANT → BASE-VARIANT → FUNCTIONAL-GROUP → PROTOCOL),
        collecting each level's own services minus the exclusions that the CHILD defined for THAT
        parent link. NOT-INHERITED exclusions are per parent-ref: a child can suppress a service
        that its direct parent brings in, and the same suppression propagates transitively.
        """
        specs = getattr(self, "_variant_specs", {})
        spec = specs.get(name)
        if spec is None:
            raise KeyError(f"no ECU variant named {name!r}")
        service_names = set()
        visited = set()
        # Walk: (current_spec, exclusions_from_child_for_this_level)
        queue = [(spec, set())]
        while queue:
            current, exclusions = queue.pop(0)
            if current.name in visited:
                continue
            visited.add(current.name)
            service_names.update(set(current.own_services) - exclusions)
            if current.parent_id is not None:
                parent = next((v for v in specs.values() if v.id == current.parent_id), None)
                if parent is not None and parent.name not in visited:
                    queue.append((parent, exclusions | set(current.excluded_services)))
        new_db = OdxDatabase(dops=self.dops, skipped=Counter(self.skipped),
                             unread_files=list(self.unread_files), layers=list(self.layers),
                             comparams=self.comparams, tables=self.tables, structures=self.structures,
                             dtcs=self.dtcs, state_charts=self.state_charts, ecu_mems=self.ecu_mems)
        new_db.services = {n: s for n, s in self.services.items() if n in service_names}
        new_db._variant_specs = specs
        return new_db


@dataclass
class _VariantSpec:
    name: str
    id: str
    layer_type: str                            # "BASE-VARIANT" or "ECU-VARIANT"
    parent_id: str = None                      # ID-REF of the PARENT-REF
    own_services: list = field(default_factory=list)      # SHORT-NAMEs from DIAG-COMMS
    excluded_services: list = field(default_factory=list) # NOT-INHERITED-DIAG-COMM SHORT-NAMEs
    comparam_refs: dict = field(default_factory=dict)     # qualified_id -> override value (str or None)


class StateMachine:
    """Tracks the current ECU state across all STATE-CHARTs in an OdxDatabase.

    Usage::

        sm = StateMachine(db)
        sm.set_state("annoyed", "on_street")
        sm.allowed(db.service("do_forward_flips"))  # True / False
        sm.current_states()  # {"annoyed": "on_street", ...}

    A service with no PRE-CONDITION-STATE-REFS is always allowed.
    """

    def __init__(self, db):
        self._db = db
        self._current = {}   # chart_id -> state_id
        for chart in db.state_charts.values():
            if chart.start_state and chart.start_state in chart.states:
                self._current[chart.id] = chart.states[chart.start_state]

    def current_states(self):
        """Return {chart_name: current_state_name} for every STATE-CHART."""
        result = {}
        for chart in self._db.state_charts.values():
            state_id = self._current.get(chart.id)
            result[chart.name] = chart.state_by_id.get(state_id, chart.start_state)
        return result

    def set_state(self, chart_name, state_name):
        """Switch a state chart to the named state; raises KeyError on unknown chart/state."""
        chart = self._db.state_charts.get(chart_name)
        if chart is None:
            raise KeyError(f"no state chart named {chart_name!r}")
        if state_name not in chart.states:
            raise KeyError(f"no state {state_name!r} in chart {chart_name!r}; "
                           f"known: {sorted(chart.states)}")
        self._current[chart.id] = chart.states[state_name]

    def allowed(self, service):
        """Return True if the service has no state restriction, or the current state is allowed."""
        if not service.allowed_state_ids:
            return True
        return bool(service.allowed_state_ids & set(self._current.values()))

    def summary(self):
        return {"states": self.current_states()}


# ---- parsing ---------------------------------------------------------------

def parse_pdx(source):
    """Parse a PDX (ZIP) file. `source` is a path, bytes, or a binary file object."""
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    db = OdxDatabase()
    texts = []
    cs_texts = []
    with zipfile.ZipFile(source) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            lower = name.lower()
            if lower.endswith(_ODX_FILE_SUFFIX):
                if info.file_size > MAX_MEMBER_BYTES:
                    raise ValueError(f"{name} is too large to read ({info.file_size} bytes)")
                texts.append((name, zf.read(info)))
            elif lower.endswith(".odx-cs"):
                if info.file_size <= MAX_MEMBER_BYTES:
                    cs_texts.append((name, zf.read(info)))
                else:
                    db.unread_files.append(name)
            elif lower.endswith((".odx-c", ".odx")) or lower == "index.xml":
                db.unread_files.append(name)
    if not texts:
        raise ValueError("no .odx-d diagnostic layer found in the PDX")
    roots = []
    for name, data in texts:
        try:
            roots.append((name, ET.fromstring(data)))
        except ET.ParseError as e:
            raise ValueError(f"{name} is not well-formed XML: {e}") from e
    _build(roots, db)
    for name, data in cs_texts:
        try:
            _parse_comparam_subset(name, ET.fromstring(data), db.comparams)
        except ET.ParseError:
            db.unread_files.append(name)
    return db


def parse_odx_d(source, name="layer.odx-d"):
    """Parse a bare .odx-d file (XML text or bytes)."""
    if isinstance(source, str):
        source = source.encode("utf-8")
    try:
        root = ET.fromstring(source)
    except ET.ParseError as e:
        raise ValueError(f"not well-formed XML: {e}") from e
    db = OdxDatabase()
    _build([(name, root)], db)
    return db


def _build(roots, db):
    # ID-REF resolution is global across layers: a variant can use DOPs and responses from another file.
    by_id = {}
    for _, root in roots:
        for el in root.iter():
            eid = el.get("ID")
            if eid:
                by_id.setdefault(eid, el)

    db._variant_specs = {}
    for name, root in roots:
        if not any(_local(e.tag) == "DIAG-LAYER-CONTAINER" for e in root.iter()):
            db.skipped["file has no DIAG-LAYER-CONTAINER"] += 1
            continue
        for dlc in root.iter():
            if _local(dlc.tag) != "DIAG-LAYER-CONTAINER":
                continue
            db.layers.append(_text(dlc, "SHORT-NAME") or name)
        _build_variant_specs(root, db._variant_specs)

    # DATA-OBJECT-PROPs: encodable ones are kept, the rest are counted.
    for eid, el in by_id.items():
        if _local(el.tag) == "DATA-OBJECT-PROP":
            dop, reason = _dop(el, by_id)
            if dop is not None:
                db.dops[eid] = dop
            else:
                db.skipped[f"DATA-OBJECT-PROP: {reason}"] += 1

    # TABLEs and STRUCTUREs (used by TABLE-KEY/TABLE-STRUCT params in responses)
    for eid, el in by_id.items():
        if _local(el.tag) == "TABLE":
            key_ref = _child(el, "KEY-DOP-REF")
            key_bits = 8  # default uint8; overridden if the referenced DOP is known
            if key_ref is not None:
                key_dop = db.dops.get(key_ref.get("ID-REF"))
                if key_dop is not None:
                    key_bits = key_dop.bits
            rows = {}
            for row in el.iter():
                if _local(row.tag) != "TABLE-ROW":
                    continue
                key_text = _text(row, "KEY")
                if key_text is None:
                    continue
                key_val = _int(key_text)
                struct_ref = _child(row, "STRUCTURE-REF")
                dop_ref = _child(row, "DATA-OBJECT-PROP-REF")
                rows[key_val] = (struct_ref.get("ID-REF") if struct_ref is not None else None,
                                 dop_ref.get("ID-REF") if dop_ref is not None else None)
            db.tables[eid] = {"key_bits": key_bits, "rows": rows}
        elif _local(el.tag) == "STRUCTURE":
            params, _, _ = _params(el, by_id, db)
            db.structures[eid] = params

    # STATE-CHARTs: collect across all layers; last definition by name wins.
    for _, root in roots:
        for el in root.iter():
            if _local(el.tag) != "STATE-CHART":
                continue
            chart = _state_chart(el)
            if chart is not None:
                db.state_charts[chart.name] = chart
    # build a flat id→short_name map across all charts (for PRE-CONDITION-STATE-REFS resolution)
    _state_id_to_name = {}
    for chart in db.state_charts.values():
        _state_id_to_name.update(chart.state_by_id)

    # DIAG-TROUBLE-CODEs: collect from all layers; last definition wins on name collision.
    for _, root in roots:
        for el in root.iter():
            if _local(el.tag) != "DIAG-TROUBLE-CODE":
                continue
            dtc = _dtc(el)
            if dtc is not None:
                db.dtcs[dtc.name] = dtc

    # ECU-MEM: collect from all layers; last definition wins on name collision.
    for _, root in roots:
        for el in root.iter():
            if _local(el.tag) != "ECU-MEM":
                continue
            mem = _ecu_mem(el)
            if mem is not None:
                db.ecu_mems[mem.name] = mem

    seen = set()
    for _, root in roots:
        for el in root.iter():
            if _local(el.tag) != "DIAG-SERVICE":
                continue
            svc = _service(el, by_id, db, _state_id_to_name)
            if svc is None:
                continue
            if svc.name in seen:
                db.skipped["duplicate DIAG-SERVICE short name"] += 1
                continue
            seen.add(svc.name)
            db.services[svc.name] = svc


def _state_chart(el):
    """Parse a STATE-CHART element; return None if SHORT-NAME is missing."""
    name = _text(el, "SHORT-NAME")
    if not name:
        return None
    chart_id = el.get("ID", "")
    start_state = None
    ss_ref = _child(el, "START-STATE-SNREF")
    if ss_ref is not None:
        start_state = ss_ref.get("SHORT-NAME")
    states = {}
    state_by_id = {}
    states_el = _child(el, "STATES")
    if states_el is not None:
        for s in states_el:
            if _local(s.tag) != "STATE":
                continue
            sn = _text(s, "SHORT-NAME")
            sid = s.get("ID", "")
            if sn:
                states[sn] = sid
                if sid:
                    state_by_id[sid] = sn
    return StateChart(name=name, id=chart_id, start_state=start_state or "",
                      states=states, state_by_id=state_by_id)


def _dtc(el):
    """Parse a DIAG-TROUBLE-CODE element; return None if SHORT-NAME or TROUBLE-CODE is missing."""
    name = _text(el, "SHORT-NAME")
    code_text = _text(el, "TROUBLE-CODE")
    if not name or code_text is None:
        return None
    try:
        code = _int(code_text)
    except (ValueError, TypeError):
        return None
    display = _text(el, "DISPLAY-TROUBLE-CODE")
    # TEXT may contain markup; extract text content from its first <p> or directly
    desc = None
    text_el = _child(el, "TEXT")
    if text_el is not None:
        p_el = _child(text_el, "p")
        if p_el is not None and p_el.text:
            desc = p_el.text.strip() or None
        elif text_el.text:
            desc = text_el.text.strip() or None
    return Dtc(name=name, code=code, display=display, description=desc)


def _ecu_mem(el):
    """Parse an ECU-MEM element; return None if SHORT-NAME is missing."""
    name = _text(el, "SHORT-NAME")
    if not name:
        return None
    segments = []
    for seg in el.iter():
        if _local(seg.tag) != "MEM-SEGMENT":
            continue
        sname = _text(seg, "SHORT-NAME") or ""
        base_text = _text(seg, "BASE-ADDRESS")
        size_text = _text(seg, "SIZE")
        try:
            base = _int(base_text) if base_text else 0
            size = _int(size_text) if size_text else 0
        except (ValueError, TypeError):
            continue
        segments.append(MemSegment(name=sname, base_address=base, size=size))
    return EcuMem(name=name, segments=segments)


def _build_variant_specs(root, specs):
    """Populate specs dict (name -> _VariantSpec) from all inheritable DIAG-LAYER types."""
    for layer_type in ("PROTOCOL", "FUNCTIONAL-GROUP", "BASE-VARIANT", "ECU-VARIANT"):
        for el in root.iter():
            if _local(el.tag) != layer_type:
                continue
            name = _text(el, "SHORT-NAME")
            eid = el.get("ID", "")
            if not name:
                continue
            own = []
            diag_comms = _child(el, "DIAG-COMMS")
            if diag_comms is not None:
                for comm in diag_comms:
                    sn = _text(comm, "SHORT-NAME")
                    if sn:
                        own.append(sn)
            parent_id = None
            excluded = []
            parent_refs = _child(el, "PARENT-REFS")
            if parent_refs is not None:
                for pr in parent_refs:
                    if _local(pr.tag) != "PARENT-REF":
                        continue
                    if parent_id is None:
                        parent_id = pr.get("ID-REF")
                    not_inh = _child(pr, "NOT-INHERITED-DIAG-COMMS")
                    if not_inh is not None:
                        for ni in not_inh:
                            if _local(ni.tag) != "NOT-INHERITED-DIAG-COMM":
                                continue
                            snref = _child(ni, "DIAG-COMM-SNREF")
                            if snref is not None:
                                sn = snref.get("SHORT-NAME")
                                if sn:
                                    excluded.append(sn)
            comparam_refs = {}
            cp_refs_el = _child(el, "COMPARAM-REFS")
            if cp_refs_el is not None:
                for ref in cp_refs_el:
                    if _local(ref.tag) != "COMPARAM-REF":
                        continue
                    qid = ref.get("ID-REF", "")
                    val = _text(ref, "SIMPLE-VALUE") or _text(ref, "VALUE")
                    if qid:
                        comparam_refs[qid] = val
            specs[name] = _VariantSpec(name=name, id=eid, layer_type=layer_type,
                                       parent_id=parent_id, own_services=own,
                                       excluded_services=excluded, comparam_refs=comparam_refs)


def _parse_comparam_subset(filename, root, comparams):
    """Extract COMPARAM definitions from a .odx-cs root into the `comparams` dict."""
    subset_name = _text(root, "COMPARAM-SUBSET", "SHORT-NAME") or filename
    for cp_el in root.iter():
        if _local(cp_el.tag) != "COMPARAM":
            continue
        cp_name = _text(cp_el, "SHORT-NAME")
        if not cp_name:
            continue
        param_class = cp_el.get("PARAM-CLASS", "")
        default_val = _text(cp_el, "PHYSICAL-DEFAULT-VALUE")
        comparams[cp_name] = {"name": cp_name, "param_class": param_class,
                              "default": default_val, "subset": subset_name}


def _dop(el, by_id):
    name = _text(el, "SHORT-NAME") or "?"
    coded = _child(el, "DIAG-CODED-TYPE")
    if coded is None:
        return None, f"{name}: no DIAG-CODED-TYPE"
    coded_xsi = _xsi_type(coded)
    if coded_xsi == "PARAM-LENGTH-INFO-TYPE":
        lk_ref = _child(coded, "LENGTH-KEY-REF")
        if lk_ref is None:
            return None, f"{name}: PARAM-LENGTH-INFO-TYPE without LENGTH-KEY-REF"
        return Dop(name, "", 0, "PARAM-LENGTH-INFO",
                   length_key_ref=lk_ref.get("ID-REF")), None
    if coded_xsi == "MIN-MAX-LENGTH-TYPE":
        min_len = _int(_text(coded, "MIN-LENGTH") or "0")
        max_text = _text(coded, "MAX-LENGTH")
        max_len = _int(max_text) if max_text is not None else None
        return Dop(name, "", 0, "MIN-MAX-LENGTH", min_len=min_len, max_len=max_len), None
    if coded_xsi != "STANDARD-LENGTH-TYPE":
        return None, f"{name}: DIAG-CODED-TYPE is not STANDARD-LENGTH-TYPE"
    base = coded.get("BASE-DATA-TYPE")
    if base not in ("A_UINT32", "A_INT32", "A_FLOAT32"):
        return None, f"{name}: base type {base} not supported"
    bits = _int(_text(coded, "BIT-LENGTH") or "0")
    if bits <= 0 or bits % 8 or bits > 64:
        return None, f"{name}: bit length {bits} is not a whole number of bytes"
    cm = _child(el, "COMPU-METHOD")
    category = _text(cm, "CATEGORY") if cm is not None else "IDENTICAL"
    unit = None
    unit_ref = _child(el, "UNIT-REF")
    if unit_ref is not None and unit_ref.get("ID-REF") in by_id:
        unit = _text(by_id[unit_ref.get("ID-REF")], "DISPLAY-NAME") or _text(by_id[unit_ref.get("ID-REF")], "SHORT-NAME")
    if category == "IDENTICAL":
        return Dop(name, base, bits, "IDENTICAL", unit=unit), None
    if cm is None:
        return None, f"{name}: no COMPU-METHOD"
    internal = _child(cm, "COMPU-INTERNAL-TO-PHYS")
    scales_el = _child(internal, "COMPU-SCALES") if internal is not None else None
    if scales_el is None:
        return None, f"{name}: COMPU-METHOD {category} has no COMPU-SCALES"
    scale_els = [c for c in scales_el if _local(c.tag) == "COMPU-SCALE"]
    if category == "TEXTTABLE":
        texts = {}
        for sc in scale_els:
            lo, hi = _text(sc, "LOWER-LIMIT"), _text(sc, "UPPER-LIMIT")
            vt = _text(sc, "COMPU-CONST", "VT")
            if lo is None or lo != hi or vt is None:
                return None, f"{name}: TEXTTABLE scale is not a single value with text"
            texts[_int(lo)] = vt
        return Dop(name, base, bits, "TEXTTABLE", texts=texts, unit=unit), None
    if category == "LINEAR":
        if len(scale_els) != 1:
            return None, f"{name}: LINEAR with {len(scale_els)} scales is not supported"
        rc = _child(scale_els[0], "COMPU-RATIONAL-COEFFS")
        if rc is None:
            return None, f"{name}: LINEAR without COMPU-RATIONAL-COEFFS"
        num = [float(c.text) for c in rc if _local(c.tag) == "COMPU-NUMERATOR" and c.text is not None]
        den = [float(c.text) for c in rc if _local(c.tag) == "COMPU-DENOMINATOR" and c.text is not None]
        if len(num) != 2 or len(den) != 1 or den[0] == 0 or num[1] == 0:
            return None, f"{name}: LINEAR coefficients not in the supported form"
        return Dop(name, base, bits, "LINEAR", coeffs=(num[0], num[1], den[0]), unit=unit), None
    if category == "SCALE-LINEAR":
        segs = []
        for sc in scale_els:
            lo_t, hi_t = _text(sc, "LOWER-LIMIT"), _text(sc, "UPPER-LIMIT")
            if lo_t is None or hi_t is None:
                return None, f"{name}: SCALE-LINEAR scale missing limits"
            rc = _child(sc, "COMPU-RATIONAL-COEFFS")
            if rc is None:
                return None, f"{name}: SCALE-LINEAR scale missing COMPU-RATIONAL-COEFFS"
            num = [float(c.text) for c in rc if _local(c.tag) == "COMPU-NUMERATOR" and c.text is not None]
            den = [float(c.text) for c in rc if _local(c.tag) == "COMPU-DENOMINATOR" and c.text is not None]
            if len(num) != 2 or len(den) != 1 or den[0] == 0:
                return None, f"{name}: SCALE-LINEAR coefficients not in the supported form"
            segs.append((float(lo_t), float(hi_t), num[0], num[1], den[0]))
        if not segs:
            return None, f"{name}: SCALE-LINEAR with no scales"
        return Dop(name, base, bits, "SCALE-LINEAR", scales=segs, unit=unit), None
    if category == "BITFIELD-TEXTTABLE":
        bits_list = []
        for sc in scale_els:
            mask_t = _text(sc, "MASK")
            lo_t = _text(sc, "LOWER-LIMIT")
            vt = _text(sc, "COMPU-CONST", "VT")
            if vt is None:
                continue
            mask = _int(mask_t) if mask_t is not None else (1 << bits) - 1
            expected = _int(lo_t) if lo_t is not None else 0
            bits_list.append((mask, expected, vt))
        if not bits_list:
            return None, f"{name}: BITFIELD-TEXTTABLE with no readable scales"
        return Dop(name, base, bits, "BITFIELD-TEXTTABLE", scales=bits_list, unit=unit), None
    if category == "TAB-NOINTP":
        tab = {}
        for sc in scale_els:
            lo_t = _text(sc, "LOWER-LIMIT")
            v_t = _text(sc, "COMPU-CONST", "V")
            if lo_t is None or v_t is None:
                continue
            try:
                tab[_int(lo_t)] = float(v_t)
            except (ValueError, TypeError):
                continue
        if not tab:
            return None, f"{name}: TAB-NOINTP with no readable entries"
        return Dop(name, base, bits, "TAB-NOINTP", texts=tab, unit=unit), None
    return None, f"{name}: COMPU-METHOD {category} not supported"


def _service(el, by_id, db, state_id_map=None):
    name = _text(el, "SHORT-NAME")
    if not name:
        db.skipped["DIAG-SERVICE without SHORT-NAME"] += 1
        return None
    req_ref = _child(el, "REQUEST-REF")
    req_el = by_id.get(req_ref.get("ID-REF")) if req_ref is not None else None
    if req_el is None:
        db.skipped["DIAG-SERVICE without a resolvable REQUEST-REF"] += 1
        return None
    request, encodable, note = _params(req_el, by_id, db)
    pos = [_response(by_id, db, r.get("ID-REF")) for r in _refs(el, "POS-RESPONSE-REFS", "POS-RESPONSE-REF")]
    neg = [_response(by_id, db, r.get("ID-REF")) for r in _refs(el, "NEG-RESPONSE-REFS", "NEG-RESPONSE-REF")]
    pos = [r for r in pos if r is not None]
    neg = [r for r in neg if r is not None]
    allowed_state_ids = set()
    pc_refs = _child(el, "PRE-CONDITION-STATE-REFS")
    if pc_refs is not None:
        for ref in pc_refs:
            if _local(ref.tag) == "PRE-CONDITION-STATE-REF":
                state_id = ref.get("ID-REF")
                if state_id:
                    allowed_state_ids.add(state_id)
    return Service(name=name, id=el.get("ID", ""), semantic=el.get("SEMANTIC", ""),
                   long_name=_text(req_el, "LONG-NAME") or "", request=request, pos_responses=pos,
                   neg_responses=neg, encodable=encodable, note=note,
                   allowed_state_ids=allowed_state_ids)


def _refs(el, container, item):
    c = _child(el, container)
    return [] if c is None else [x for x in c if _local(x.tag) == item]


def _response(by_id, db, eid):
    el = by_id.get(eid)
    if el is None:
        return None
    params, complete, _ = _params(el, by_id, db)
    return Response(name=_text(el, "SHORT-NAME") or eid, params=params, complete=complete)


def _params(el, by_id, db):
    """Return (params, encodable, note) for a REQUEST or a response element."""
    params, encodable, note = [], True, None
    container = _child(el, "PARAMS")
    if container is None:
        return params, encodable, note
    for p_el in container:
        if _local(p_el.tag) != "PARAM":
            continue
        p = _param(p_el, by_id, db.dops)
        if p is _SKIP:
            continue
        if p is None:
            encodable = False
            note = note or f"parameter type {_xsi_type(p_el)} is not supported"
            db.skipped[f"parameter type {_xsi_type(p_el)}"] += 1
            continue
        if p.kind == "VALUE" and p.dop is None:
            encodable = False
            note = note or f"parameter {p.name} has no encodable DOP-REF"
        params.append(p)
    params.sort(key=lambda p: p.byte_pos)
    return params, encodable, note


_SKIP = object()  # sentinel: param is valid but contributes nothing to the PDU (e.g. SYSTEM)


def _param(el, by_id, dops):
    kind = _xsi_type(el)
    name = _text(el, "SHORT-NAME") or "?"
    if kind == "SYSTEM":
        return _SKIP  # SYSTEM params store meta-attributes; they are not encoded in the PDU
    if kind not in ("CODED-CONST", "VALUE", "MATCHING-REQUEST-PARAM", "TABLE-KEY", "TABLE-STRUCT",
                    "NRC-CONST", "LENGTH-KEY", "END-OF-PDU-FIELD", "PHYS-CONST", "DYNAMIC"):
        return None
    byte_pos = _int(_text(el, "BYTE-POSITION") or "0")
    bit_offset = _int(_text(el, "BIT-POSITION") or "0")
    p = Param(name=name, kind=kind, byte_pos=byte_pos, bit_offset=bit_offset)
    if kind == "CODED-CONST":
        coded = _text(el, "CODED-VALUE")
        bits = _text(el, "DIAG-CODED-TYPE", "BIT-LENGTH")
        if coded is None or bits is None:
            return None
        p.coded, p.bits = _int(coded), _int(bits)
    elif kind == "VALUE":
        ref = _child(el, "DOP-REF")
        p.default = _text(el, "PHYSICAL-DEFAULT-VALUE")
        if ref is not None and ref.get("ID-REF") in dops:
            p.dop = dops[ref.get("ID-REF")]
            p.bits = p.dop.bits
    elif kind == "MATCHING-REQUEST-PARAM":
        req_pos, blen = _text(el, "REQUEST-BYTE-POS"), _text(el, "BYTE-LENGTH")
        if req_pos is None or blen is None:
            return None
        p.request_byte_pos = _int(req_pos)
        p.bits = _int(blen) * 8
    elif kind == "TABLE-KEY":
        ref = _child(el, "TABLE-REF")
        if ref is None:
            return None
        p.table_id = ref.get("ID-REF")
        p.bits = 8  # resolved to TABLE key_bits at decode time; default uint8
    elif kind == "TABLE-STRUCT":
        ref = _child(el, "TABLE-KEY-REF")
        if ref is None:
            return None
        p.table_key_ref = ref.get("ID-REF")
        p.bits = 0  # variable length; TABLE-STRUCT is decoded after TABLE-KEY
    elif kind == "LENGTH-KEY":
        ref = _child(el, "DOP-REF")
        p.length_key_id = _text(el, "ID")   # <ID> child element text, referenced by LENGTH-KEY-REF
        if ref is not None and ref.get("ID-REF") in dops:
            p.dop = dops[ref.get("ID-REF")]
            p.bits = p.dop.bits
    elif kind in ("END-OF-PDU-FIELD", "DYNAMIC"):
        p.bits = 0  # variable: absorbs all remaining bytes from this position
    elif kind == "PHYS-CONST":
        ref = _child(el, "DOP-REF")
        phys_val = _text(el, "PHYS-CONSTANT-VALUE")
        if phys_val is None or ref is None or ref.get("ID-REF") not in dops:
            return None
        p.dop = dops[ref.get("ID-REF")]
        p.bits = p.dop.bits
        p.default = phys_val   # physical value as string; encoded at request-encode time
    else:  # NRC-CONST
        coded_type = _child(el, "DIAG-CODED-TYPE")
        bits_text = _text(coded_type, "BIT-LENGTH") if coded_type is not None else None
        p.bits = _int(bits_text) if bits_text else 8
        vals_el = _child(el, "DIAG-CODED-VALUES")
        if vals_el is not None:
            p.nrc_values = [_int(v.text) for v in vals_el
                            if _local(v.tag) == "DIAG-CODED-VALUE" and v.text]
        else:
            p.nrc_values = []
    return p


# ---- encoding and decoding -------------------------------------------------

def _coerce(dop, value):
    """Turn a user-supplied value (JSON number, bool or string) into what the DOP expects."""
    if dop.kind in ("TEXTTABLE", "BITFIELD-TEXTTABLE"):
        if isinstance(value, bool):
            value = "true" if value else "false"
        return value
    if isinstance(value, str):
        try:
            value = float(value) if dop.base_type == "A_FLOAT32" else int(value, 0)
        except ValueError:
            try:
                value = float(value)
            except ValueError:
                raise ValueError(f"{dop.name}: {value!r} is not a number") from None
    if isinstance(value, bool):
        value = int(value)
    return value


def _to_internal(dop, value):
    """Physical value -> internal (coded) value."""
    value = _coerce(dop, value)
    if dop.kind == "TEXTTABLE":
        if isinstance(value, str):
            for internal, text in dop.texts.items():
                if text.lower() == value.strip().lower():
                    return internal
            raise ValueError(f"{dop.name}: {value!r} is not one of {sorted(dop.texts.values())}")
        if value in dop.texts:
            return value
        raise ValueError(f"{dop.name}: {value!r} is not a coded value")
    if dop.kind == "BITFIELD-TEXTTABLE":
        # Accept integer (raw bit pattern) or a single VT label string
        if isinstance(value, str):
            for _mask, expected, vt in dop.scales:
                if vt.lower() == value.strip().lower():
                    return expected
            raise ValueError(f"{dop.name}: {value!r} not found in BITFIELD labels")
        return int(value)
    if dop.kind == "TAB-NOINTP":
        if isinstance(value, str):
            raise ValueError(f"{dop.name}: TAB-NOINTP expects a numeric physical value, got {value!r}")
        for internal, phys in dop.texts.items():
            if abs(float(value) - phys) < 1e-9:
                return internal
        raise ValueError(f"{dop.name}: {value} has no exact TAB-NOINTP entry")
    if isinstance(value, str):
        raise ValueError(f"{dop.name}: expected a number, got {value!r}")
    if dop.kind == "LINEAR":
        c0, c1, den = dop.coeffs
        internal = (float(value) * den - c0) / c1
        value = round(internal) if dop.base_type != "A_FLOAT32" else internal
    elif dop.kind == "SCALE-LINEAR":
        fv = float(value)
        for lo, hi, c0, c1, den in dop.scales:
            if c1 == 0:
                continue
            candidate = (fv * den - c0) / c1
            if lo <= candidate <= hi:
                value = round(candidate) if dop.base_type != "A_FLOAT32" else candidate
                break
        else:
            raise ValueError(f"{dop.name}: {value} does not fall in any SCALE-LINEAR segment")
    if dop.base_type == "A_FLOAT32":
        return float(value)
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"{dop.name}: {value} is not an integer")
        value = int(value)
    return value


def _to_physical(dop, internal):
    """Internal (coded) value -> physical value, as text where the DOP says so."""
    if dop.kind == "TEXTTABLE":
        return dop.texts.get(internal, internal)
    if dop.kind == "BITFIELD-TEXTTABLE":
        labels = [vt for mask, expected, vt in dop.scales if (internal & mask) == expected]
        return ", ".join(labels) if labels else internal
    if dop.kind == "TAB-NOINTP":
        return dop.texts.get(internal, internal)
    if dop.kind == "LINEAR":
        c0, c1, den = dop.coeffs
        return (c0 + c1 * internal) / den
    if dop.kind == "SCALE-LINEAR":
        for lo, hi, c0, c1, den in dop.scales:
            if lo <= internal <= hi:
                return (c0 + c1 * internal) / den
        return internal
    return internal


def _coerce_bytes(value):
    """Coerce a value to bytes for PARAM-LENGTH-INFO parameters: bytes/bytearray, hex string, or list of ints."""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, list):
        return bytes(value)
    if isinstance(value, str):
        s = value.strip()
        if s.startswith(("0x", "0X")):
            s = s[2:]
        return bytes.fromhex(s)
    raise ValueError(f"expected bytes, hex string or list of ints for variable-length parameter, got {type(value).__name__}")


def _raw_bytes(dop, internal):
    if dop.base_type == "A_FLOAT32":
        if dop.bits != 32:
            raise ValueError(f"{dop.name}: only 32-bit floats are supported")
        return struct.pack(">f", float(internal))
    signed = dop.base_type == "A_INT32"
    bits = dop.bits
    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)
    if not lo <= internal <= hi:
        raise ValueError(f"{dop.name}: {internal} does not fit in {bits} bits")
    return (internal & ((1 << bits) - 1)).to_bytes(bits // 8, "big")


def _from_raw(dop, raw):
    if dop.base_type == "A_FLOAT32":
        return struct.unpack(">f", raw)[0]
    value = int.from_bytes(raw, "big", signed=dop.base_type == "A_INT32")
    return value


def _read_bits(data, byte_pos, bit_offset, num_bits):
    """Extract num_bits starting at bit_offset within byte_pos (Intel/LSB-first bit numbering).

    Works for values that span multiple bytes.  For byte-aligned params (bit_offset=0, num_bits%8==0)
    this is equivalent to int.from_bytes(data[byte_pos:byte_pos+num_bits//8], 'big').
    """
    result = 0
    abs_start = byte_pos * 8 + bit_offset
    for i in range(num_bits):
        byte_idx = (abs_start + i) // 8
        bit_idx = (abs_start + i) % 8
        if byte_idx < len(data):
            result |= ((data[byte_idx] >> bit_idx) & 1) << i
    return result


def encode_request(service, params=None):
    """Build the raw UDS request bytes for a service.

    `params` maps VALUE parameter names to physical values. CODED-CONST bytes come from the ODX file and
    cannot be set. Missing VALUE parameters use PHYSICAL-DEFAULT-VALUE. For LENGTH-KEY / PARAM-LENGTH-INFO
    pairs, supply the data as the VALUE param's value (bytes, hex string, or list of ints); the LENGTH-KEY
    byte is computed automatically from the data length. Anything the ODX does not cover raises ValueError.
    """
    if not service.encodable:
        raise ValueError(f"service {service.name} cannot be encoded: {service.note}")
    params = dict(params or {})
    known = {p.name: p for p in service.request}
    unknown = sorted(set(params) - set(known))
    if unknown:
        raise ValueError(f"unknown parameter(s) for {service.name}: {', '.join(unknown)}")
    # Pre-collect raw bytes for all PARAM-LENGTH-INFO VALUE params so LENGTH-KEY params can use them.
    lk_raw = {}  # length_key_id -> bytes
    for p in service.request:
        if p.kind == "VALUE" and p.dop is not None and p.dop.kind == "PARAM-LENGTH-INFO":
            val = params.get(p.name, p.default)
            if val is None:
                raise ValueError(f"missing value for parameter {p.name}")
            lk_raw[p.dop.length_key_ref] = _coerce_bytes(val)
    out = bytearray()
    for p in service.request:
        if p.kind == "CODED-CONST":
            if p.name in params:
                raise ValueError(f"{p.name} is fixed by the ODX file and cannot be set")
            raw = p.coded.to_bytes(p.bits // 8, "big")
        elif p.kind == "PHYS-CONST":
            if p.name in params:
                raise ValueError(f"{p.name} is a physical constant and cannot be set")
            raw = _raw_bytes(p.dop, _to_internal(p.dop, p.default))
        elif p.kind == "LENGTH-KEY":
            data = lk_raw.get(p.length_key_id)
            if data is None:
                raise ValueError(f"LENGTH-KEY {p.name}: no corresponding PARAM-LENGTH-INFO parameter found")
            if p.dop is None:
                raise ValueError(f"LENGTH-KEY {p.name}: no DOP to encode the length value")
            raw = _raw_bytes(p.dop, len(data) * 8)
        elif p.kind == "VALUE" and p.dop is not None and p.dop.kind == "PARAM-LENGTH-INFO":
            raw = lk_raw[p.dop.length_key_ref]
        elif p.kind in ("END-OF-PDU-FIELD", "DYNAMIC"):
            value = params.get(p.name, b"")
            raw = _coerce_bytes(value) if value else b""
        elif p.kind == "VALUE" and p.dop is not None and p.dop.kind == "MIN-MAX-LENGTH":
            value = params.get(p.name, p.default)
            if value is None:
                raw = b""
            else:
                raw = _coerce_bytes(value)
                if len(raw) < p.dop.min_len:
                    raise ValueError(f"{p.name}: data too short ({len(raw)} < {p.dop.min_len})")
                if p.dop.max_len is not None and len(raw) > p.dop.max_len:
                    raise ValueError(f"{p.name}: data too long ({len(raw)} > {p.dop.max_len})")
        elif p.kind == "VALUE":
            value = params.get(p.name, p.default)
            if value is None:
                raise ValueError(f"missing value for parameter {p.name} (no PHYSICAL-DEFAULT-VALUE)")
            raw = _raw_bytes(p.dop, _to_internal(p.dop, value))
        else:
            raise ValueError(f"{p.name}: a request cannot carry a {p.kind} parameter")
        end = p.byte_pos + len(raw)
        if len(out) < end:
            out.extend(b"\x00" * (end - len(out)))
        out[p.byte_pos:end] = raw
    return bytes(out)


def _decode_params(response, data, request, db=None):
    values = {}
    # First pass: decode LENGTH-KEY params so their values are available for PARAM-LENGTH-INFO below.
    lk_values = {}  # length_key_id -> bit count (int)
    for p in response.params:
        if p.kind != "LENGTH-KEY" or p.dop is None:
            continue
        size = p.dop.bits // 8
        raw = data[p.byte_pos:p.byte_pos + size]
        if len(raw) >= size:
            lk_values[p.length_key_id] = _from_raw(p.dop, raw)

    for p in response.params:
        if p.kind in ("CODED-CONST", "PHYS-CONST"):
            continue
        if p.kind == "LENGTH-KEY":
            if p.length_key_id in lk_values:
                values[p.name] = lk_values[p.length_key_id]
            continue
        if p.kind == "VALUE" and p.dop is not None and p.dop.kind == "PARAM-LENGTH-INFO":
            bit_count = lk_values.get(p.dop.length_key_ref)
            if bit_count is None:
                continue
            byte_count = bit_count // 8
            raw = data[p.byte_pos:p.byte_pos + byte_count]
            values[p.name] = raw.hex()
            continue
        if p.kind in ("END-OF-PDU-FIELD", "DYNAMIC"):
            values[p.name] = data[p.byte_pos:].hex()
            continue
        if p.kind == "VALUE" and p.dop is not None and p.dop.kind == "MIN-MAX-LENGTH":
            values[p.name] = data[p.byte_pos:].hex()
            continue
        if p.kind == "MATCHING-REQUEST-PARAM":
            if request is None:
                continue
            raw = request[p.request_byte_pos:p.request_byte_pos + p.bits // 8]
            values[p.name] = int.from_bytes(raw, "big")
            continue
        if p.kind == "TABLE-KEY":
            if db is None:
                continue
            table = db.tables.get(p.table_id, {})
            key_bits = table.get("key_bits", 8)
            size = key_bits // 8
            raw = data[p.byte_pos:p.byte_pos + size]
            if len(raw) < size:
                raise ValueError(f"response too short for TABLE-KEY {p.name}")
            values[p.name] = int.from_bytes(raw, "big")
            continue
        if p.kind == "TABLE-STRUCT":
            if db is None:
                continue
            # Find the TABLE-KEY param whose value was already decoded
            key_param = next((q for q in response.params
                              if q.kind == "TABLE-KEY" and q.name in values), None)
            if key_param is None:
                continue
            key_val = values[key_param.name]
            table = db.tables.get(key_param.table_id, {})
            struct_offset = key_param.byte_pos + table.get("key_bits", 8) // 8
            struct_id, dop_id = table.get("rows", {}).get(key_val, (None, None))
            if struct_id is not None:
                struct_params = db.structures.get(struct_id, [])
                sub = Response(name="", params=struct_params, complete=True)
                try:
                    sub_vals = _decode_params(sub, data[struct_offset:], request, db)
                    values.update(sub_vals)
                except Exception:
                    pass
            elif dop_id is not None:
                dop = db.dops.get(dop_id)
                if dop is not None:
                    size = dop.bits // 8
                    raw = data[struct_offset:struct_offset + size]
                    if len(raw) >= size:
                        values[p.name] = _to_physical(dop, _from_raw(dop, raw))
            continue
        if p.dop is None:
            continue
        if p.bit_offset or p.bits % 8:
            raw_int = _read_bits(data, p.byte_pos, p.bit_offset, p.bits)
            raw = raw_int.to_bytes((p.bits + 7) // 8, "big")
        else:
            size = p.bits // 8
            raw = data[p.byte_pos:p.byte_pos + size]
            if len(raw) < size:
                raise ValueError(f"response too short for {p.name}")
        values[p.name] = _to_physical(p.dop, _from_raw(p.dop, raw))
    return values


def _matches(response, data, request):
    if not response.complete:
        return False
    for p in response.params:
        if p.kind in ("LENGTH-KEY", "END-OF-PDU-FIELD", "PHYS-CONST", "DYNAMIC"):
            continue
        if p.kind == "VALUE" and p.dop is not None and p.dop.kind == "MIN-MAX-LENGTH":
            continue
        if p.kind == "CODED-CONST":
            if p.bit_offset or p.bits % 8:
                actual = _read_bits(data, p.byte_pos, p.bit_offset, p.bits)
                if actual != p.coded:
                    return False
            else:
                size = p.bits // 8
                if data[p.byte_pos:p.byte_pos + size] != p.coded.to_bytes(size, "big"):
                    return False
        elif p.kind == "MATCHING-REQUEST-PARAM" and request is not None:
            size = p.bits // 8
            if data[p.byte_pos:p.byte_pos + size] != request[p.request_byte_pos:p.request_byte_pos + size]:
                return False
        elif p.kind == "NRC-CONST" and p.nrc_values:
            size = p.bits // 8
            raw = data[p.byte_pos:p.byte_pos + size]
            if len(raw) < size or int.from_bytes(raw, "big") not in p.nrc_values:
                return False
    return True


def generate_testcases(db, variant=None):
    """Return a Python source string with one pytest function per encodable ODX service.

    The generated module requires `_db` to be set to a parsed OdxDatabase before running.
    `variant` selects a specific ECU variant; if None, all services in `db` are included.
    """
    if variant is not None:
        db = db.for_variant(variant)
    header = [
        '"""Auto-generated ODX test cases — edit or extend before running."""',
        f"# variant: {variant or 'all'}  services: {len(db.services)} total,"
        f" {sum(1 for s in db.services.values() if s.encodable)} encodable",
        "",
        "from opensdv.core.odx import encode_request, decode_response",
        "",
        "_db = None  # set before running: _db = odx.parse_pdx('your.pdx')",
        "",
        "",
    ]
    lines = list(header)
    for name, svc in sorted(db.services.items()):
        if not svc.encodable:
            lines.append(f"# skipped: {name!r} — {svc.note}")
            continue
        example = {}
        missing = []
        for p in svc.request:
            if p.kind != "VALUE":
                continue
            if p.default is not None:
                continue
            if p.dop is None:
                missing.append(p.name)
                continue
            if p.dop.kind == "TEXTTABLE" and p.dop.texts:
                example[p.name] = next(iter(sorted(p.dop.texts.values())))
            else:
                example[p.name] = 0
        sid_comment = f"  # SID 0x{svc.sid:02X}" if svc.sid is not None else ""
        lines.append(f"def test_{name}(client):{sid_comment}")
        if svc.long_name:
            lines.append(f'    """{svc.long_name}"""')
        if missing:
            lines.append(f"    # TODO: provide values for: {', '.join(missing)}")
        if example:
            lines.append(f"    params = {example!r}")
        else:
            lines.append(f"    params = {{}}")
        lines.append(f"    req = encode_request(_db.service({name!r}), params)")
        lines.append(f"    resp = client.request(req)")
        lines.append(f"    assert resp, \"no response from {name!r}\"")
        lines.append("")
    return "\n".join(lines)


def decode_response(service, data, request=None, db=None):
    """Decode a raw UDS response using the service's ODX POS-/NEG-RESPONSE definitions.

    `request` is the request bytes that were sent; it is needed to check MATCHING-REQUEST-PARAM fields.
    `db` is the OdxDatabase; required for TABLE-KEY/TABLE-STRUCT response decoding.
    A response that matches none of the definitions is returned with `unmatched: True`, not as an error.
    """
    data = bytes(data)
    if not data:
        raise ValueError("empty response")
    if data[0] == 0x7F:
        nrc = data[2] if len(data) > 2 else None
        for resp in service.neg_responses:
            if _matches(resp, data, request):
                values = _decode_params(resp, data, request, db)
                return {"service": service.name, "positive": False, "response_definition": resp.name,
                        "nrc": None if nrc is None else f"0x{nrc:02X}",
                        "meaning": NRC.get(nrc, "unknown"), "response": values}
        return {"service": service.name, "positive": False, "unmatched": True,
                "nrc": None if nrc is None else f"0x{nrc:02X}", "meaning": NRC.get(nrc, "unknown")}
    for resp in service.pos_responses:
        if _matches(resp, data, request):
            return {"service": service.name, "positive": True, "response_definition": resp.name,
                    "response": _decode_params(resp, data, request, db)}
    return {"service": service.name, "positive": True, "unmatched": True, "response_hex": data.hex()}
