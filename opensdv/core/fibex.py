"""FIBEX (ASAM MCD-2 NET) subset: classic CAN and CAN FD clusters, ECU sender and receiver roles,
frames, PDUs, signals, and linear/text signal codings.

Parsing is namespace-agnostic (elements are matched by local name), like core/arxml.py.
Supported:
  CLUSTER (ID; BAUD-RATE anywhere below it; CHANNEL IDs)
  ECU (ID) -> CONNECTORS/CONNECTOR (CHANNEL-REF; OUTPUTS/OUTPUT-PORT and INPUTS/INPUT-PORT, each with
      FRAME-TRIGGERING-REF) - an output port is a frame the ECU transmits, an input port one it receives
  FRAME-TRIGGERINGS/FRAME-TRIGGERING (ID, IDENTIFIER, FRAME-REF) - the CAN identifier
  FRAMES/FRAME (ID, BYTE-LENGTH, PDU-INSTANCES/PDU-INSTANCE with PDU-REF and BIT-POSITION;
      CAN-FRAME-SPEC/IS-FD for CAN FD flag; CAN-FRAME-SPEC/IS-EXTENDED-IDENTIFIER for 29-bit IDs)
  PDUS/PDU (ID, BYTE-LENGTH, SIGNAL-INSTANCES/SIGNAL-INSTANCE with SIGNAL-REF and BIT-POSITION)
  SIGNALS/SIGNAL (ID, BIT-LENGTH, CODING-REF)
  CODINGS/CODING (ID; COMPU-METHOD with CATEGORY IDENTICAL, LINEAR, TEXTTABLE, or
      SCALE-LINEAR-AND-TEXTTABLE; LINEAR uses COMPU-RATIONAL-COEFFS; TEXTTABLE uses COMPU-VTAB
      LOWER-LIMIT/COMPU-CONST VT; SCALE-LINEAR-AND-TEXTTABLE uses COMPU-VTAB-RANGE with text
      ranges decoded as labels and linear ranges decoded as raw*factor+offset)
Not supported (ignored, or refused by validate()): LIN, FlexRay and Ethernet extensions, multiplexed
PDUs, and controller bit timing (read past, not used). Element names here follow the FIBEX 4.1.2
namespaces; the tag details beyond those listed above are not checked against the official XSD.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

CLASSIC_MAX_ID = 0x7FF
EXTENDED_MAX_ID = 0x1FFFFFFF
CLASSIC_MAX_BYTES = 8
FD_MAX_BYTES = 64
# Valid CAN FD payload lengths (DLC table: 0-8, then 12, 16, 20, 24, 32, 48, 64)
_FD_VALID_LENGTHS = frozenset(range(9)) | {12, 16, 20, 24, 32, 48, 64}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child_text(el, name):
    for c in el:
        if _local(c.tag) == name and c.text and c.text.strip():
            return c.text.strip()
    return None


def _child_ref(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c.get("ID-REF")
    return None


def _walk(el, *path):
    cur = [el]
    for name in path:
        cur = [c for e in cur for c in e if _local(c.tag) == name]
    return cur


def _descendant_text(el, name):
    for c in el.iter():
        if _local(c.tag) == name and c.text and c.text.strip():
            return c.text.strip()
    return None


@dataclass
class Signal:
    name: str
    bit_position: int  # absolute, within the frame (PDU position plus signal position)
    bit_length: int
    factor: float = 1.0   # physical = raw * factor + offset (IDENTICAL → 1.0/0.0)
    offset: float = 0.0
    # TEXTTABLE / SCALE-LINEAR-AND-TEXTTABLE: list of (lo, hi, text) ranges; None → linear only
    text_ranges: list = field(default_factory=lambda: None)


@dataclass
class Frame:
    name: str  # FRAME-TRIGGERING ID; senders and receivers refer to this name
    can_id: int
    length: int  # bytes
    frame_ref: str
    cluster: str = ""
    signals: list = field(default_factory=list)
    is_fd: bool = False        # True when CAN-FRAME-SPEC/IS-FD == "true"
    is_brs: bool = False       # True when CAN-FRAME-SPEC/IS-BRS == "true" (bit rate switch)
    is_extended: bool = False  # True for 29-bit identifiers (IS-EXTENDED-IDENTIFIER or id > 0x7FF)


@dataclass
class Ecu:
    name: str
    channels: list = field(default_factory=list)
    tx_frames: list = field(default_factory=list)  # frame triggering names this ECU outputs
    rx_frames: list = field(default_factory=list)  # frame triggering names this ECU inputs


@dataclass
class LINFrame:
    name: str             # FRAME-TRIGGERING ID
    lin_id: int           # 0-63 LIN identifier
    length: int           # bytes (1-8)
    frame_ref: str
    cluster: str = ""


@dataclass
class FlexRayFrame:
    name: str             # FRAME-TRIGGERING ID
    slot_id: int          # static slot (1-based) or None for dynamic
    minislot_id: int      # dynamic minislot id or None for static
    length: int           # bytes
    frame_ref: str
    cluster: str = ""


@dataclass
class Fibex:
    version: str = ""
    clusters: dict = field(default_factory=dict)             # name -> {"baud_rate": int or None, "channels": [names]}
    ecus: dict = field(default_factory=dict)
    frames: dict = field(default_factory=dict)               # triggering name -> Frame (CAN)
    lin_clusters: dict = field(default_factory=dict)         # name -> {"baudrate": int or None, "channels": [names]}
    lin_frames: dict = field(default_factory=dict)           # triggering name -> LINFrame
    flexray_clusters: dict = field(default_factory=dict)     # name -> {"cycle_ms": float, "minislot_ms": float,
                                                             #           "channels": [names]}
    flexray_frames: dict = field(default_factory=dict)       # triggering name -> FlexRayFrame

    def summary(self):
        return {"version": self.version, "clusters": self.clusters,
                "ecus": {n: {"tx": e.tx_frames, "rx": e.rx_frames} for n, e in self.ecus.items()},
                "frames": [{"name": f.name, "id": f"0x{f.can_id:03X}" if f.can_id is not None else None,
                            "length": f.length, "fd": f.is_fd, "brs": f.is_brs, "extended": f.is_extended, "cluster": f.cluster,
                            "sender": sender_of(self, f.name),
                            "signals": [{"name": s.name, "bit_position": s.bit_position,
                                         "bit_length": s.bit_length,
                                         "factor": s.factor, "offset": s.offset,
                                         "text_ranges": s.text_ranges} for s in f.signals]}
                           for f in self.frames.values()],
                "lin_clusters": self.lin_clusters,
                "lin_frames": [{"name": f.name, "lin_id": f.lin_id, "length": f.length,
                                 "cluster": f.cluster, "sender": sender_of(self, f.name)}
                                for f in self.lin_frames.values()],
                "flexray_clusters": self.flexray_clusters,
                "flexray_frames": [{"name": f.name, "slot_id": f.slot_id,
                                     "minislot_id": f.minislot_id, "length": f.length,
                                     "cluster": f.cluster, "sender": sender_of(self, f.name)}
                                    for f in self.flexray_frames.values()]}


def sender_of(fibex, frame_name):
    """The ECU whose output port carries this frame, or None. Two senders are reported by validate()."""
    senders = [e.name for e in fibex.ecus.values() if frame_name in e.tx_frames]
    return senders[0] if len(senders) == 1 else None


def parse(text):
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError(f"not well-formed XML: {e}") from e
    if _local(root.tag) != "FIBEX":
        raise ValueError("root element is not FIBEX")
    fib = Fibex(version=root.get("VERSION", ""))
    channel_cluster = {}         # channel ID -> CAN cluster ID
    lin_channel_cluster = {}     # channel ID -> LIN cluster ID
    flexray_channel_cluster = {} # channel ID -> FlexRay cluster ID
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "CLUSTER" and el.get("ID"):
            baud = _descendant_text(el, "BAUD-RATE")
            fd_baud = _descendant_text(el, "CAN-FD-BAUDRATE")
            channels = [c.get("ID") for c in el.iter() if _local(c.tag) == "CHANNEL" and c.get("ID")]
            fib.clusters[el.get("ID")] = {
                "baud_rate": int(baud) if baud else None,
                "fd_baud_rate": int(fd_baud) if fd_baud else None,
                "channels": channels,
            }
            for ch in channels:
                channel_cluster[ch] = el.get("ID")
        elif tag == "LIN-CLUSTER" and el.get("ID"):
            baudrate = _descendant_text(el, "BAUDRATE") or _descendant_text(el, "BAUD-RATE")
            channels = [c.get("ID") for c in el.iter() if _local(c.tag) == "CHANNEL" and c.get("ID")]
            fib.lin_clusters[el.get("ID")] = {"baudrate": int(baudrate) if baudrate else None,
                                               "channels": channels}
            for ch in channels:
                lin_channel_cluster[ch] = el.get("ID")
        elif tag == "FLEXRAY-CLUSTER" and el.get("ID"):
            # CYCLE-DURATION is in nanoseconds in FIBEX 4.1.2
            cycle_ns = _descendant_text(el, "CYCLE-DURATION")
            minislot_ns = _descendant_text(el, "MINISLOT-LENGTH")
            channels = [c.get("ID") for c in el.iter() if _local(c.tag) == "CHANNEL" and c.get("ID")]
            fib.flexray_clusters[el.get("ID")] = {
                "cycle_ms": int(cycle_ns) / 1e6 if cycle_ns else None,
                "minislot_ms": int(minislot_ns) / 1e6 if minislot_ns else None,
                "channels": channels,
            }
            for ch in channels:
                flexray_channel_cluster[ch] = el.get("ID")

    # Parse CODING elements: coding_id -> (factor, offset, text_ranges_or_None)
    coding_defs = {}
    for el in root.iter():
        if _local(el.tag) != "CODING" or not el.get("ID"):
            continue
        factor, offset, text_ranges = 1.0, 0.0, None
        for method in el.iter():
            if _local(method.tag) != "COMPU-METHOD":
                continue
            category = (_child_text(method, "CATEGORY") or "").upper()
            if category == "IDENTICAL":
                break
            if category == "LINEAR":
                for coeffs_el in method.iter():
                    if _local(coeffs_el.tag) == "COMPU-RATIONAL-COEFFS":
                        num_el = next((c for c in coeffs_el if _local(c.tag) == "COMPU-NUMERATOR"), None)
                        den_el = next((c for c in coeffs_el if _local(c.tag) == "COMPU-DENOMINATOR"), None)
                        if num_el is not None:
                            vs = [float(v.text) for v in num_el if _local(v.tag) == "V" and v.text]
                            if len(vs) >= 2:
                                offset, factor = vs[0], vs[1]
                        if den_el is not None:
                            denoms = [float(v.text) for v in den_el if _local(v.tag) == "V" and v.text]
                            if denoms and denoms[0] not in (0.0, 1.0):
                                factor /= denoms[0]
                        break
                break
            if category in ("TEXTTABLE", "SCALE-LINEAR-AND-TEXTTABLE"):
                text_ranges = []
                # COMPU-VTAB (exact matches) and COMPU-VTAB-RANGE (lo-hi ranges)
                for vtab in method.iter():
                    if _local(vtab.tag) not in ("COMPU-VTAB", "COMPU-VTAB-RANGE"):
                        continue
                    for scale in vtab:
                        if _local(scale.tag) != "COMPU-SCALE":
                            continue
                        lo_t = _child_text(scale, "LOWER-LIMIT")
                        hi_t = _child_text(scale, "UPPER-LIMIT") or lo_t
                        if lo_t is None:
                            continue
                        # Text entry?
                        vt = None
                        for const in scale.iter():
                            if _local(const.tag) == "VT" and const.text:
                                vt = const.text.strip()
                                break
                        if vt is not None:
                            try:
                                lo, hi = int(float(lo_t)), int(float(hi_t))
                                text_ranges.append((lo, hi, vt))
                            except (ValueError, TypeError):
                                pass
                        elif category == "SCALE-LINEAR-AND-TEXTTABLE":
                            # Linear sub-range: extract coefficients (use first one found)
                            for coeffs_el in scale.iter():
                                if _local(coeffs_el.tag) == "COMPU-RATIONAL-COEFFS":
                                    num_el = next(
                                        (c for c in coeffs_el if _local(c.tag) == "COMPU-NUMERATOR"), None)
                                    den_el = next(
                                        (c for c in coeffs_el if _local(c.tag) == "COMPU-DENOMINATOR"), None)
                                    if num_el is not None and factor == 1.0 and offset == 0.0:
                                        vs = [float(v.text) for v in num_el
                                              if _local(v.tag) == "V" and v.text]
                                        if len(vs) >= 2:
                                            offset, factor = vs[0], vs[1]
                                    if den_el is not None:
                                        denoms = [float(v.text) for v in den_el
                                                  if _local(v.tag) == "V" and v.text]
                                        if denoms and denoms[0] not in (0.0, 1.0):
                                            factor /= denoms[0]
                                    break
                break
        coding_defs[el.get("ID")] = (factor, offset, text_ranges)

    triggers, lin_triggers, flexray_triggers, frame_defs, pdu_defs, signal_defs = {}, {}, {}, {}, {}, {}
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "LIN-FRAME-TRIGGERING" and el.get("ID"):
            lin_triggers[el.get("ID")] = (_child_text(el, "IDENTIFIER"), _child_ref(el, "FRAME-REF"))
        elif tag == "FLEXRAY-FRAME-TRIGGERING" and el.get("ID"):
            slot_id = _child_text(el, "SLOT-ID")
            minislot_id = _child_text(el, "MINISLOT-ID")
            flexray_triggers[el.get("ID")] = (
                int(slot_id) if slot_id else None,
                int(minislot_id) if minislot_id else None,
                _child_ref(el, "FRAME-REF"),
            )
        elif tag == "FRAME-TRIGGERING" and el.get("ID"):
            triggers[el.get("ID")] = (_child_text(el, "IDENTIFIER"), _child_ref(el, "FRAME-REF"))
        elif tag == "FRAME" and el.get("ID"):
            length = _child_text(el, "BYTE-LENGTH")
            pdus = [(_child_ref(p, "PDU-REF"), int(_child_text(p, "BIT-POSITION") or 0))
                    for p in _walk(el, "PDU-INSTANCES", "PDU-INSTANCE")]
            can_spec = next((c for c in el if _local(c.tag) == "CAN-FRAME-SPEC"), None)
            is_fd = can_spec is not None and (_child_text(can_spec, "IS-FD") or "").lower() == "true"
            is_brs = can_spec is not None and (_child_text(can_spec, "IS-BRS") or "").lower() == "true"
            is_ext = can_spec is not None and (_child_text(can_spec, "IS-EXTENDED-IDENTIFIER") or "").lower() == "true"
            frame_defs[el.get("ID")] = (int(length) if length else None, pdus, is_fd, is_brs, is_ext)
        elif tag == "PDU" and el.get("ID"):
            length = _child_text(el, "BYTE-LENGTH")
            sigs = [(_child_ref(s, "SIGNAL-REF"), int(_child_text(s, "BIT-POSITION") or 0))
                    for s in _walk(el, "SIGNAL-INSTANCES", "SIGNAL-INSTANCE")]
            pdu_defs[el.get("ID")] = (int(length) if length else None, sigs)
        elif tag == "SIGNAL" and el.get("ID"):
            length = _child_text(el, "BIT-LENGTH")
            coding_ref = _child_ref(el, "CODING-REF")
            signal_defs[el.get("ID")] = (int(length) if length else None, coding_ref)

    for el in root.iter():
        if _local(el.tag) != "ECU" or not el.get("ID"):
            continue
        ecu = Ecu(el.get("ID"))
        for con in _walk(el, "CONNECTORS", "CONNECTOR"):
            channel = _child_ref(con, "CHANNEL-REF")
            if channel:
                ecu.channels.append(channel)
            for port in _walk(con, "OUTPUTS", "OUTPUT-PORT"):
                ref = _child_ref(port, "FRAME-TRIGGERING-REF")
                if ref:
                    ecu.tx_frames.append(ref)
                    _assign_cluster(fib, triggers, ref, channel_cluster.get(channel))
                    _assign_lin_cluster(fib, lin_triggers, ref, lin_channel_cluster.get(channel))
                    _assign_flexray_cluster(fib, flexray_triggers, ref,
                                            flexray_channel_cluster.get(channel))
            for port in _walk(con, "INPUTS", "INPUT-PORT"):
                ref = _child_ref(port, "FRAME-TRIGGERING-REF")
                if ref:
                    ecu.rx_frames.append(ref)
                    _assign_cluster(fib, triggers, ref, channel_cluster.get(channel))
                    _assign_lin_cluster(fib, lin_triggers, ref, lin_channel_cluster.get(channel))
                    _assign_flexray_cluster(fib, flexray_triggers, ref,
                                            flexray_channel_cluster.get(channel))
        fib.ecus[ecu.name] = ecu

    for name, (ident, frame_ref) in triggers.items():
        length, pdus, is_fd, is_brs, is_ext_flag = frame_defs.get(frame_ref, (None, [], False, False, False))
        signals = []
        for pdu_ref, pdu_pos in pdus:
            _, sigs = pdu_defs.get(pdu_ref, (None, []))
            for sig_ref, sig_pos in sigs:
                bit_len, coding_ref = signal_defs.get(sig_ref, (None, None))
                factor, offset, text_ranges = (coding_defs.get(coding_ref, (1.0, 0.0, None))
                                               if coding_ref else (1.0, 0.0, None))
                signals.append(Signal(sig_ref, pdu_pos + sig_pos, bit_len, factor, offset, text_ranges))
        frame = fib.frames.get(name)
        cluster = frame.cluster if frame else ""
        if ident is None:
            can_id = None
        else:
            try:
                can_id = int(ident, 0)
            except ValueError as e:
                raise ValueError(f"frame {name} has a bad IDENTIFIER: {ident}") from e
        is_extended = is_ext_flag or (can_id is not None and can_id > CLASSIC_MAX_ID)
        fib.frames[name] = Frame(name, can_id, length, frame_ref or "", cluster, signals, is_fd, is_brs, is_extended)

    for name, (ident, frame_ref) in lin_triggers.items():
        length, _, _, _, _ = frame_defs.get(frame_ref, (None, [], False, False, False))
        frame = fib.lin_frames.get(name)
        cluster = frame.cluster if frame else ""
        if ident is None:
            lin_id = None
        else:
            try:
                lin_id = int(ident, 0)
            except ValueError as e:
                raise ValueError(f"LIN frame {name} has a bad IDENTIFIER: {ident}") from e
        fib.lin_frames[name] = LINFrame(name, lin_id, length, frame_ref or "", cluster)

    for name, (slot_id, minislot_id, frame_ref) in flexray_triggers.items():
        length, _, _, _, _ = frame_defs.get(frame_ref, (None, [], False, False, False))
        frame = fib.flexray_frames.get(name)
        cluster = frame.cluster if frame else ""
        fib.flexray_frames[name] = FlexRayFrame(name, slot_id, minislot_id, length,
                                                 frame_ref or "", cluster)
    return fib


def _assign_cluster(fib, triggers, ref, cluster):
    frame = fib.frames.get(ref)
    if frame is None and ref in triggers:
        ident, frame_ref = triggers[ref]
        frame = Frame(ref, None, None, frame_ref or "")
        fib.frames[ref] = frame
    if frame is not None and cluster and not frame.cluster:
        frame.cluster = cluster


def _assign_lin_cluster(fib, lin_triggers, ref, cluster):
    if ref not in lin_triggers:
        return
    frame = fib.lin_frames.get(ref)
    if frame is None:
        frame = LINFrame(ref, None, None, "")
        fib.lin_frames[ref] = frame
    if cluster and not frame.cluster:
        frame.cluster = cluster


def _assign_flexray_cluster(fib, flexray_triggers, ref, cluster):
    if ref not in flexray_triggers:
        return
    frame = fib.flexray_frames.get(ref)
    if frame is None:
        frame = FlexRayFrame(ref, None, None, None, "")
        fib.flexray_frames[ref] = frame
    if cluster and not frame.cluster:
        frame.cluster = cluster


def validate(fibex):
    """Checks a parsed description: IDs and lengths are valid (classic CAN or CAN FD), frame references
    resolve, signals fit without overlapping, each frame has at most one sender, and every ECU port names
    a known frame."""
    problems = []
    if not fibex.frames and not fibex.lin_frames and not fibex.flexray_frames:
        problems.append("no FRAME-TRIGGERING elements found")
    for name, c in fibex.clusters.items():
        if not c["baud_rate"]:
            problems.append(f"cluster {name} has no BAUD-RATE")
    for name, frame in fibex.frames.items():
        if frame.can_id is None:
            problems.append(f"frame {name} has no IDENTIFIER")
        elif frame.is_extended and frame.can_id > EXTENDED_MAX_ID:
            problems.append(f"frame {name} extended identifier 0x{frame.can_id:X} exceeds 29-bit max")
        elif not frame.is_extended and frame.can_id > CLASSIC_MAX_ID:
            problems.append(f"frame {name} identifier 0x{frame.can_id:X} exceeds 11-bit max; set IS-EXTENDED-IDENTIFIER")
        if frame.is_fd:
            if frame.length is None or frame.length not in _FD_VALID_LENGTHS or frame.length == 0:
                problems.append(f"frame {name} length {frame.length} is not a valid CAN FD DLC length")
        elif frame.length is None or not 1 <= frame.length <= CLASSIC_MAX_BYTES:
            problems.append(f"frame {name} length must be 1-8 bytes for classic CAN")
        if not frame.frame_ref:
            problems.append(f"frame {name} has no FRAME-REF")
        used = set()
        for sig in frame.signals:
            if sig.bit_length is None:
                problems.append(f"signal {sig.name} has no BIT-LENGTH")
                continue
            if frame.length is not None and sig.bit_position + sig.bit_length > frame.length * 8:
                problems.append(f"signal {sig.name} does not fit in frame {name}")
                continue
            bits = set(range(sig.bit_position, sig.bit_position + sig.bit_length))
            if bits & used:
                problems.append(f"signal {sig.name} overlaps another signal in frame {name}")
            used |= bits
    for name, frame in fibex.lin_frames.items():
        if frame.lin_id is None:
            problems.append(f"LIN frame {name} has no IDENTIFIER")
        elif not 0 <= frame.lin_id <= 0x3F:
            problems.append(f"LIN frame {name} identifier {frame.lin_id} out of range (0-63)")
        if frame.length is None or not 1 <= frame.length <= 8:
            problems.append(f"LIN frame {name} length must be 1-8 bytes")
    for name, frame in fibex.flexray_frames.items():
        if frame.slot_id is None and frame.minislot_id is None:
            problems.append(f"FlexRay frame {name} has neither SLOT-ID nor MINISLOT-ID")
        if frame.length is None or not 1 <= frame.length <= 254:
            problems.append(f"FlexRay frame {name} length must be 1-254 bytes")
    all_frames = set(fibex.frames) | set(fibex.lin_frames) | set(fibex.flexray_frames)
    for ecu in fibex.ecus.values():
        for ref in ecu.tx_frames + ecu.rx_frames:
            if ref not in all_frames:
                problems.append(f"ECU {ecu.name} references unknown frame {ref}")
        for ref in ecu.tx_frames:
            if ref in fibex.frames:
                senders = [e.name for e in fibex.ecus.values() if ref in e.tx_frames]
                if len(senders) > 1:
                    problems.append(f"frame {ref} has more than one sender: {', '.join(senders)}")
    return problems


def _extract_bits(data: bytes, bit_position: int, bit_length: int) -> int:
    """Extract bit_length bits starting at bit_position using Intel (LSB-first) ordering."""
    raw = 0
    for i in range(bit_length):
        byte_idx = (bit_position + i) // 8
        bit_idx = (bit_position + i) % 8
        if byte_idx < len(data):
            raw |= ((data[byte_idx] >> bit_idx) & 1) << i
    return raw


def decode_frame(frame: Frame, data: bytes) -> dict:
    """Decode signal values from frame bytes.

    IDENTICAL/LINEAR codings return a float (raw * factor + offset).
    TEXTTABLE and SCALE-LINEAR-AND-TEXTTABLE codings return the matching text label when
    the raw value falls within a defined range, or a float for unmapped linear ranges.
    Returns {signal_name: value}.
    """
    result = {}
    for sig in frame.signals:
        if sig.bit_length is None:
            continue
        raw = _extract_bits(data, sig.bit_position, sig.bit_length)
        if sig.text_ranges is not None:
            matched = next((text for lo, hi, text in sig.text_ranges if lo <= raw <= hi), None)
            result[sig.name] = matched if matched is not None else raw * sig.factor + sig.offset
        else:
            result[sig.name] = raw * sig.factor + sig.offset
    return result


def tx_messages(fibex, ecu_name, period_ms=100):
    """Raw node TX specs for the frames one ECU outputs, zero payload at the frame's byte length."""
    ecu = fibex.ecus.get(ecu_name)
    if ecu is None:
        raise KeyError(f"unknown ECU {ecu_name}")
    specs = []
    for ref in ecu.tx_frames:
        frame = fibex.frames[ref]
        spec = {"id": frame.can_id, "data": "00" * frame.length, "period_ms": period_ms}
        if frame.is_fd:
            spec["brs"] = True
        specs.append(spec)
    return specs


def lin_schedule(fibex, master_ecu, slot_ms=10):
    """Build a LinMaster schedule table from the LIN frames in a parsed FIBEX.

    All LIN frames whose triggering name appears in `master_ecu`'s OUTPUT-PORTs are published as
    master-send entries (zero-padded to the frame's length).  All other LIN frames (slave responses)
    appear as header-only entries — the master sends the header and waits for the slave.

    Returns a list of dicts suitable for LinMaster(channel, table).
    """
    if not fibex.lin_frames:
        raise ValueError("FIBEX has no LIN-FRAME-TRIGGERING elements")
    ecu = fibex.ecus.get(master_ecu)
    if ecu is None:
        raise KeyError(f"unknown ECU {master_ecu!r}")
    master_tx = set(ecu.tx_frames)
    table = []
    for ref, frame in fibex.lin_frames.items():
        if frame.lin_id is None or frame.length is None:
            continue
        entry = {"frame_id": frame.lin_id, "slot_ms": slot_ms}
        if ref in master_tx:
            entry["data"] = "00" * frame.length
        table.append(entry)
    return table


def flexray_cluster_config(fibex, cluster_id):
    """Extract FlexRayCluster constructor kwargs from a parsed FIBEX FlexRay cluster.

    Returns a dict with keys: cycle_ms, minislot_ms, slots, dynamic_slots — suitable for
    FlexRayCluster(channel, **flexray_cluster_config(fib, cluster_id)).
    """
    cl = fibex.flexray_clusters.get(cluster_id)
    if cl is None:
        raise KeyError(f"unknown FlexRay cluster {cluster_id!r}")
    static_slots = []
    dynamic_slot_ids = []
    for frame in fibex.flexray_frames.values():
        if frame.cluster != cluster_id:
            continue
        if frame.slot_id is not None and frame.length is not None:
            static_slots.append({"slot": frame.slot_id, "data": "00" * frame.length})
        elif frame.minislot_id is not None:
            dynamic_slot_ids.append(frame.minislot_id)
    return {
        "cycle_ms": cl["cycle_ms"],
        "minislot_ms": cl["minislot_ms"],
        "slots": static_slots,
        "dynamic_slots": sorted(dynamic_slot_ids),
    }
