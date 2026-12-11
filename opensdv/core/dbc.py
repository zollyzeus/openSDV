"""DBC database: parse messages/signals, encode and decode payloads (Intel and Motorola bit order)."""
import re
from dataclasses import dataclass, field

_BO = re.compile(r"^BO_\s+(\d+)\s+(\w+)\s*:\s*(\d+)\s+(\S+)")
_SG = re.compile(r'^\s*SG_\s+(\w+)\s*(M|m\d+)?\s*:\s*(\d+)\|(\d+)@([01])([+-])\s*'
                 r'\(([-+0-9.eE]+),([-+0-9.eE]+)\)\s*\[([-+0-9.eE]+)\|([-+0-9.eE]+)\]\s*"([^"]*)"\s*(.*)$')


@dataclass
class Signal:
    name: str
    start: int
    length: int
    big_endian: bool
    signed: bool
    factor: float
    offset: float
    minimum: float
    maximum: float
    unit: str
    receivers: list = field(default_factory=list)
    mux: object = None  # None = always present; "M" = multiplexer switch; int = present when switch == int


@dataclass
class Message:
    id: int
    name: str
    dlc: int
    sender: str
    signals: dict = field(default_factory=dict)

    def to_dict(self):
        return {"id": self.id, "id_hex": f"0x{self.id:03X}", "name": self.name, "dlc": self.dlc,
                "sender": self.sender,
                "signals": [{"name": s.name, "start": s.start, "length": s.length,
                             "endian": "big" if s.big_endian else "little", "signed": s.signed,
                             "factor": s.factor, "offset": s.offset, "unit": s.unit,
                             "min": s.minimum, "max": s.maximum,
                             "mux": s.mux} for s in self.signals.values()]}


def parse(text: str):
    messages, current = {}, None
    for raw in text.splitlines():
        line = raw.rstrip()
        bo = _BO.match(line)
        if bo:
            current = Message(int(bo.group(1)), bo.group(2), int(bo.group(3)), bo.group(4))
            messages[current.id] = current
            continue
        sg = _SG.match(line)
        if sg and current is not None:
            mux_tag = sg.group(2)
            mux = None
            if mux_tag == "M":
                mux = "M"
            elif mux_tag:
                mux = int(mux_tag[1:])
            s = Signal(name=sg.group(1), start=int(sg.group(3)), length=int(sg.group(4)),
                       big_endian=sg.group(5) == "0", signed=sg.group(6) == "-",
                       factor=float(sg.group(7)), offset=float(sg.group(8)),
                       minimum=float(sg.group(9)), maximum=float(sg.group(10)), unit=sg.group(11),
                       receivers=[r for r in sg.group(12).replace(",", " ").split() if r], mux=mux)
            current.signals[s.name] = s
    return messages


def _bit_positions(sig: Signal):
    """Bit numbers (LSB-first within the payload) in the order they form the raw value, MSB first."""
    if not sig.big_endian:
        return [sig.start + i for i in range(sig.length)][::-1]  # LSB at start; reversed -> MSB first
    positions, b = [], sig.start
    for _ in range(sig.length):
        positions.append(b)
        b = b - 1 if b % 8 != 0 else b + 15
    return positions


def extract_raw(data: bytes, sig: Signal) -> int:
    raw = 0
    for pos in _bit_positions(sig):
        byte = pos // 8
        bit = (data[byte] >> (pos % 8)) & 1 if byte < len(data) else 0
        raw = (raw << 1) | bit
    if sig.signed and raw & (1 << (sig.length - 1)):
        raw -= 1 << sig.length
    return raw


def insert_raw(buf: bytearray, sig: Signal, raw: int):
    raw &= (1 << sig.length) - 1
    for i, pos in enumerate(_bit_positions(sig)):
        bit = (raw >> (sig.length - 1 - i)) & 1
        byte = pos // 8
        if bit:
            buf[byte] |= 1 << (pos % 8)
        else:
            buf[byte] &= ~(1 << (pos % 8)) & 0xFF


def decode(msg: Message, data: bytes) -> dict:
    out = {}
    switch = next((s for s in msg.signals.values() if s.mux == "M"), None)
    switch_value = None
    if switch is not None:
        switch_value = extract_raw(data, switch) * switch.factor + switch.offset
        out[switch.name] = switch_value
    for sig in msg.signals.values():
        if sig.mux == "M":
            continue
        if sig.mux is not None and (switch_value is None or int(switch_value) != sig.mux):
            continue  # signal not present in this multiplexer frame
        out[sig.name] = extract_raw(data, sig) * sig.factor + sig.offset
    return out


def encode(msg: Message, values: dict) -> bytes:
    buf = bytearray(msg.dlc)
    switch = next((s for s in msg.signals.values() if s.mux == "M"), None)
    if switch is not None and switch.name not in values:
        raise KeyError(f"multiplexed message {msg.name} needs its switch signal {switch.name}")
    for name, phys in values.items():
        sig = msg.signals.get(name)
        if sig is None:
            raise KeyError(f"unknown signal {name} in message {msg.name}")
        if sig.mux not in (None, "M") and switch is not None and int(values[switch.name]) != sig.mux:
            raise ValueError(f"{name} is multiplexed on {switch.name}={sig.mux}, not {values[switch.name]}")
        raw = round((float(phys) - sig.offset) / sig.factor)
        insert_raw(buf, sig, raw)
    return bytes(buf)
