"""LIN description file (LDF) import: signals, frames, and schedule tables.

Supported: LIN_description_file header, Nodes (Master and Slaves), Signals, Frames and Schedule_tables.
A frame published by the master carries its signals' initial values. A frame published by a slave is a
response slot: the master sends the header and collects the slave's answer.
"""
import re
from dataclasses import dataclass, field


@dataclass
class Signal:
    name: str
    size: int
    init: int
    publisher: str
    subscribers: list


@dataclass
class Frame:
    name: str
    frame_id: int
    publisher: str
    length: int
    layout: list  # [(signal name, offset bits)]


@dataclass
class Ldf:
    protocol: str = ""
    speed_kbps: float = 0.0
    master: str = ""
    slaves: list = field(default_factory=list)
    signals: dict = field(default_factory=dict)
    frames: dict = field(default_factory=dict)
    schedules: dict = field(default_factory=dict)  # name -> [(frame name, delay ms)]

    def summary(self):
        return {"protocol": self.protocol, "speed_kbps": self.speed_kbps, "master": self.master,
                "slaves": self.slaves, "signals": len(self.signals), "frames": len(self.frames),
                "schedules": {n: len(e) for n, e in self.schedules.items()}}

    def frame_bytes(self, frame_name, values=None):
        """Pack a master-published frame from signal values (defaults to initial values)."""
        frame = self.frames[frame_name]
        out = bytearray(frame.length)
        for sig_name, offset in frame.layout:
            sig = self.signals[sig_name]
            if offset + sig.size > frame.length * 8:
                raise ValueError(f"signal {sig_name} does not fit in frame {frame_name}")
            value = (values or {}).get(sig_name, sig.init)
            raw = int(value) & ((1 << sig.size) - 1)
            for bit in range(sig.size):
                if (raw >> bit) & 1:
                    pos = offset + bit
                    out[pos // 8] |= 1 << (pos % 8)
        return bytes(out)

    def schedule_table(self, name):
        """LinMaster table entries for a schedule. Master frames carry data; slave frames are responses."""
        if name not in self.schedules:
            raise KeyError(f"unknown schedule table {name}")
        table = []
        for frame_name, delay in self.schedules[name]:
            frame = self.frames[frame_name]
            entry = {"frame_id": frame.frame_id, "slot_ms": delay}
            if frame.publisher == self.master:
                entry["data"] = self.frame_bytes(frame_name).hex()
            table.append(entry)
        return table


def _blocks(text, keyword):
    m = re.search(keyword + r"\s*\{", text)
    if not m:
        return []
    depth, i = 1, m.end()
    start = i
    while i < len(text) and depth:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    return [line.strip() for line in text[start:i - 1].split(";") if line.strip()]


def validate(ldf):
    """Checks a parsed description: every frame signal exists and fits, and every scheduled frame exists."""
    problems = []
    for frame in ldf.frames.values():
        used = set()
        for sig_name, offset in frame.layout:
            if sig_name not in ldf.signals:
                problems.append(f"frame {frame.name} uses unknown signal {sig_name}")
                continue
            size = ldf.signals[sig_name].size
            if offset + size > frame.length * 8:
                problems.append(f"signal {sig_name} does not fit in frame {frame.name}")
                continue
            bits = set(range(offset, offset + size))
            if bits & used:
                problems.append(f"signal {sig_name} overlaps another signal in frame {frame.name}")
            used |= bits
    for table, entries in ldf.schedules.items():
        for frame_name, _ in entries:
            if frame_name not in ldf.frames:
                problems.append(f"schedule {table} uses unknown frame {frame_name}")
    return problems


def parse(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    ldf = Ldf()
    m = re.search(r'LIN_protocol_version\s*=\s*"([^"]+)"', text)
    ldf.protocol = m.group(1) if m else ""
    m = re.search(r"LIN_speed\s*=\s*([\d.]+)\s*kbps", text)
    ldf.speed_kbps = float(m.group(1)) if m else 0.0

    for item in _blocks(text, "Nodes"):
        if item.startswith("Master"):
            ldf.master = item.split(":")[1].split(",")[0].strip()
        elif item.startswith("Slaves"):
            ldf.slaves = [s.strip() for s in item.split(":", 1)[1].split(",") if s.strip()]

    for item in _blocks(text, "Signals"):
        name, rest = item.split(":", 1)
        parts = [p.strip() for p in rest.split(",")]
        ldf.signals[name.strip()] = Signal(name.strip(), int(parts[0], 0), int(parts[1], 0), parts[2], parts[3:])

    frames_text = text.split("Frames", 1)[1].split("Schedule_tables", 1)[0] if "Frames" in text else ""
    for m in re.finditer(r"(\w+)\s*:\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*(\w+)\s*,\s*(\d+)\s*\{([^}]*)\}", frames_text):
        name, frame_id, publisher, length, body = m.group(1), int(m.group(2), 0), m.group(3), int(m.group(4)), m.group(5)
        layout = []
        for entry in body.split(";"):
            if entry.strip():
                sig, offset = [p.strip() for p in entry.split(",")]
                layout.append((sig, int(offset, 0)))
        ldf.frames[name] = Frame(name, frame_id, publisher, length, layout)

    tables_text = text.split("Schedule_tables", 1)[1] if "Schedule_tables" in text else ""
    for m in re.finditer(r"(\w+)\s*\{((?:[^{}]|\{[^{}]*\})*)\}", tables_text):
            name, body = m.group(1), m.group(2)
            entries = []
            for e in re.finditer(r"(\w+)\s+delay\s+([\d.]+)\s*ms", body):
                entries.append((e.group(1), float(e.group(2))))
            ldf.schedules[name] = entries
    return ldf
