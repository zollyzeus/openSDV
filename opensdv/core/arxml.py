"""AUTOSAR ARXML subset: ECU instances, CAN clusters, CAN frame triggerings and their sender/receiver ECUs
-> a vECU description.

Supported elements (namespace-agnostic):
  ECU-INSTANCE (SHORT-NAME)
  CAN-CLUSTER (SHORT-NAME, BAUDRATE)
  CAN-FRAME-TRIGGERING (SHORT-NAME, IDENTIFIER, FRAME-REF, FRAME-PORT-REFS/FRAME-PORT-REF)
  FRAME (SHORT-NAME, FRAME-LENGTH, PDU-TO-FRAME-MAPPINGS)
  FRAME-PORT (SHORT-NAME, COMMUNICATION-DIRECTION = IN | OUT | INOUT), nested in its owning ECU as
    ECU-INSTANCE > CONNECTORS > COMMUNICATION-CONNECTOR > ECU-COMM-PORT-INSTANCES > FRAME-PORT
  I-SIGNAL (SHORT-NAME, LENGTH in bits)
  I-SIGNAL-I-PDU (SHORT-NAME, I-SIGNAL-TO-PDU-MAPPINGS > I-SIGNAL-TO-I-PDU-MAPPING with
    I-SIGNAL-REF, START-POSITION in bits, PACKING-BYTE-ORDER)
Anything else is ignored. This is not a full AUTOSAR tool; it is enough to generate a vECU bus setup from
the communication matrix of a system description.

Sender mapping: a FRAME-PORT-REF (DEST="FRAME-PORT") on a CAN-FRAME-TRIGGERING holds the absolute reference
path of a FRAME-PORT: the SHORT-NAMEs of its identifiable ancestors joined by "/", e.g.
"/Comm/Engine_ECU/PT_CAN_Conn/EngineStatus_Tx". The referenced FRAME-PORT with direction OUT makes its owning
ECU-INSTANCE a sender of the frame, IN a receiver, INOUT both. Frames without a resolvable FRAME-PORT-REF
carry no sender information (senders == [] and receivers == []).

Signal mapping: FRAME > PDU-TO-FRAME-MAPPINGS > PDU-TO-FRAME-MAPPING > PDU-REF (→ I-SIGNAL-I-PDU) chains
I-SIGNAL-I-PDU > I-SIGNAL-TO-PDU-MAPPINGS > I-SIGNAL-TO-I-PDU-MAPPING > I-SIGNAL-REF (→ I-SIGNAL) with
START-POSITION (LSbit, Intel numbering) and PACKING-BYTE-ORDER. Signal length comes from I-SIGNAL/LENGTH.
factor/offset default to 1/0 (COMPU-METHOD not parsed — extend later if needed).

Verified against a hand-written sample (opensdv/samples/comm_matrix_senders.arxml) and the tests in
opensdv/tests/test_arxml.py. The element nesting follows the AUTOSAR schema as documented by the
autosar-data-abstraction library's connect_to_ecu(ecu, Out|In) API; it is not checked against a file exported
by a commercial tool.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _text(el, name):
    for child in el.iter():
        if _local(child.tag) == name and child.text:
            return child.text.strip()
    return None


def _text_direct(el, name):
    """SHORT-NAME and similar values that belong to this element, not to a nested child."""
    for child in el:
        if _local(child.tag) == name and child.text:
            return child.text.strip()
    return None


@dataclass
class ArxmlSignal:
    name: str
    start_bit: int      # LSbit position, Intel (little-endian) numbering
    length: int         # bits
    big_endian: bool    # MOST-SIGNIFICANT-BYTE-FIRST
    factor: float = 1.0
    offset: float = 0.0
    unit: str = ""


@dataclass
class Frame:
    name: str
    can_id: int
    length: int
    cluster: str = ""
    senders: list = field(default_factory=list)    # ECUs with a FRAME-PORT of direction OUT (or INOUT)
    receivers: list = field(default_factory=list)  # ECUs with a FRAME-PORT of direction IN (or INOUT)
    signals: list = field(default_factory=list)    # ArxmlSignal list (from I-SIGNAL-I-PDU mapping)

    @property
    def sender(self):
        return self.senders[0] if self.senders else ""


@dataclass
class ArxmlDescription:
    ecus: list = field(default_factory=list)
    clusters: dict = field(default_factory=dict)  # name -> baudrate
    frames: list = field(default_factory=list)

    @property
    def has_sender_mapping(self):
        return any(f.senders or f.receivers for f in self.frames)

    def sent_by(self, ecu):
        """Frames the given ECU transmits according to the ARXML."""
        return [f for f in self.frames if ecu in f.senders]

    def received_by(self, ecu):
        """Frames the given ECU receives according to the ARXML."""
        return [f for f in self.frames if ecu in f.receivers]

    def summary(self):
        return {"ecus": self.ecus, "clusters": self.clusters, "has_sender_mapping": self.has_sender_mapping,
                "frames": [{"name": f.name, "id": f"0x{f.can_id:03X}", "length": f.length, "cluster": f.cluster,
                            "senders": f.senders, "receivers": f.receivers,
                            "signals": [{"name": s.name, "start_bit": s.start_bit, "length": s.length,
                                         "endian": "big" if s.big_endian else "little",
                                         "factor": s.factor, "offset": s.offset, "unit": s.unit}
                                        for s in f.signals]}
                           for f in self.frames]}


def _abs_path(el, parents):
    """Reference path of an identifiable element: the SHORT-NAMEs of its ancestors-or-self that carry one."""
    parts = []
    node = el
    while node is not None:
        name = _text_direct(node, "SHORT-NAME")
        if name:
            parts.append(name)
        node = parents.get(node)
    return "/" + "/".join(reversed(parts))


def _owner_ecu(el, parents):
    node = parents.get(el)
    while node is not None:
        if _local(node.tag) == "ECU-INSTANCE":
            return _text_direct(node, "SHORT-NAME") or ""
        node = parents.get(node)
    return ""


def parse(text):
    root = ET.fromstring(text)
    desc = ArxmlDescription()
    parents = {child: parent for parent in root.iter() for child in parent}
    frame_lengths = {}
    frame_pdu_refs = {}   # FRAME short-name -> [pdu_ref_path, ...]
    ports = {}            # FRAME-PORT reference path -> (owning ECU, direction)
    isignals = {}         # I-SIGNAL ref path -> length_bits
    pdus = {}             # I-SIGNAL-I-PDU ref path -> [(isignal_ref, start_bit, big_endian), ...]

    for el in root.iter():
        tag = _local(el.tag)
        if tag == "FRAME":
            name = _text_direct(el, "SHORT-NAME")
            length = _text_direct(el, "FRAME-LENGTH")
            if name and length is not None:
                frame_lengths[name] = int(length)
            # collect PDU-TO-FRAME-MAPPINGS
            if name:
                refs = []
                for child in el.iter():
                    if _local(child.tag) == "PDU-REF" and child.text:
                        refs.append(child.text.strip())
                if refs:
                    frame_pdu_refs[name] = refs
        elif tag == "I-SIGNAL":
            sig_name = _text_direct(el, "SHORT-NAME")
            length = _text_direct(el, "LENGTH")
            if sig_name and length is not None:
                isignals[_abs_path(el, parents)] = int(length)
        elif tag == "I-SIGNAL-I-PDU":
            pdu_name = _text_direct(el, "SHORT-NAME")
            if pdu_name is None:
                continue
            pdu_path = _abs_path(el, parents)
            mappings = []
            for mapping in el.iter():
                if _local(mapping.tag) != "I-SIGNAL-TO-I-PDU-MAPPING":
                    continue
                sig_ref = None
                start = None
                big = False
                for child in mapping:
                    ctag = _local(child.tag)
                    if ctag == "I-SIGNAL-REF" and child.text:
                        sig_ref = child.text.strip()
                    elif ctag == "START-POSITION" and child.text:
                        start = int(child.text.strip())
                    elif ctag == "PACKING-BYTE-ORDER" and child.text:
                        big = "MOST-SIGNIFICANT-BYTE-FIRST" in child.text.upper()
                if sig_ref is not None and start is not None:
                    mappings.append((sig_ref, start, big))
            if mappings:
                pdus[pdu_path] = mappings
        elif tag == "CAN-CLUSTER":
            name = _text_direct(el, "SHORT-NAME")
            baud = _text_direct(el, "BAUDRATE")
            if name:
                desc.clusters[name] = int(baud) if baud else 500000
        elif tag == "ECU-INSTANCE":
            name = _text_direct(el, "SHORT-NAME")
            if name:
                desc.ecus.append(name)
        elif tag == "FRAME-PORT":
            direction = _text_direct(el, "COMMUNICATION-DIRECTION")
            ecu = _owner_ecu(el, parents)
            if direction and ecu:
                ports[_abs_path(el, parents)] = (ecu, direction.upper())

    for el in root.iter():
        if _local(el.tag) != "CAN-FRAME-TRIGGERING":
            continue
        name = _text_direct(el, "SHORT-NAME")
        ident = _text_direct(el, "IDENTIFIER")
        frame_ref = _text(el, "FRAME-REF")
        if name is None or ident is None:
            continue
        ref_name = (frame_ref or "").rsplit("/", 1)[-1]
        length = frame_lengths.get(ref_name, 8)
        frame = Frame(name, int(ident, 0), length)

        # sender/receiver mapping
        for ref in el.iter():
            if _local(ref.tag) != "FRAME-PORT-REF" or not ref.text:
                continue
            if ref.get("DEST", "FRAME-PORT") != "FRAME-PORT":
                continue
            hit = ports.get(ref.text.strip())
            if hit is None:
                continue
            ecu, direction = hit
            if direction in ("OUT", "INOUT") and ecu not in frame.senders:
                frame.senders.append(ecu)
            if direction in ("IN", "INOUT") and ecu not in frame.receivers:
                frame.receivers.append(ecu)

        # signal mapping via I-SIGNAL-I-PDU
        for pdu_path in frame_pdu_refs.get(ref_name, []):
            for sig_ref, start_bit, big_endian in pdus.get(pdu_path, []):
                sig_len = isignals.get(sig_ref, 0)
                if sig_len == 0:
                    continue
                sig_short = sig_ref.rsplit("/", 1)[-1]
                frame.signals.append(ArxmlSignal(name=sig_short, start_bit=start_bit,
                                                  length=sig_len, big_endian=big_endian))

        desc.frames.append(frame)
    return desc


def tx_messages(desc, period_ms=100, ecu=None):
    """Node TX specs (raw, zero payload). With `ecu`, only the frames that ECU sends per the ARXML; without it,
    every frame in the description (the behaviour before sender mapping)."""
    frames = desc.frames if ecu is None else desc.sent_by(ecu)
    return [{"id": f.can_id, "data": "00" * f.length, "period_ms": period_ms} for f in frames]
