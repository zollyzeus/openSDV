"""Firmware loader: ELF, Intel HEX, Motorola S-record, raw BIN.

Each upload is stored under FIRMWARE_DIR/<id>/ with a JSON record. Every format is reduced to
(address, bytes) segments so targets can load it the same way.
"""
import json
import uuid
from datetime import datetime
from io import BytesIO
from pathlib import Path

from opensdv.config import FIRMWARE_DIR

try:
    from elftools.elf.elffile import ELFFile
except ImportError:  # pragma: no cover - reported by `opensdv check`
    ELFFile = None


def detect_format(data: bytes, filename: str = "") -> str:
    if data[:4] == b"\x7fELF":
        return "ELF"
    text = data[:64].lstrip()
    # A leading ':' or 'S<digit>' selects the text format; the parser then rejects malformed content
    if text[:1] == b":":
        return "HEX"
    if text[:2] in (b"S0", b"S1", b"S2", b"S3", b"S5", b"S7", b"S8", b"S9"):
        return "SREC"
    return "BIN"


def parse_hex(data: bytes):
    segments, base = [], 0
    for raw in data.decode("ascii", errors="strict").splitlines():
        line = raw.strip()
        if not line:
            continue
        if not line.startswith(":"):
            raise ValueError("Intel HEX line must start with ':'")
        body = bytes.fromhex(line[1:])
        if sum(body) & 0xFF:
            raise ValueError("Intel HEX checksum mismatch")
        count, addr, rtype = body[0], (body[1] << 8) | body[2], body[3]
        payload = body[4:4 + count]
        if rtype == 0x00:
            segments.append((base + addr, payload))
        elif rtype == 0x01:
            break
        elif rtype == 0x04:
            base = ((payload[0] << 8) | payload[1]) << 16
        elif rtype == 0x02:
            base = ((payload[0] << 8) | payload[1]) << 4
    return _merge(segments)


def parse_srec(data: bytes):
    segments = []
    for raw in data.decode("ascii", errors="strict").splitlines():
        line = raw.strip()
        if not line or line[0] != "S":
            continue
        rtype = line[1]
        body = bytes.fromhex(line[2:])
        if sum(body) & 0xFF != 0xFF:
            raise ValueError("S-record checksum mismatch")
        addr_len = {"1": 2, "2": 3, "3": 4}.get(rtype)
        if addr_len is None:
            continue
        addr = int.from_bytes(body[1:1 + addr_len], "big")
        segments.append((addr, body[1 + addr_len:-1]))
    return _merge(segments)


def _merge(segments):
    merged = []
    for addr, payload in sorted(segments, key=lambda s: s[0]):
        if merged and merged[-1][0] + len(merged[-1][1]) == addr:
            merged[-1] = (merged[-1][0], merged[-1][1] + payload)
        else:
            merged.append((addr, bytes(payload)))
    return merged


def parse_elf(data: bytes):
    if ELFFile is None:
        raise RuntimeError("pyelftools is not installed")
    elf = ELFFile(BytesIO(data))
    segments = [(seg["p_paddr"], seg.data()) for seg in elf.iter_segments()
                if seg["p_type"] == "PT_LOAD" and seg["p_filesz"] > 0]
    symbols = []
    symtab = elf.get_section_by_name(".symtab")
    if symtab:
        for sym in symtab.iter_symbols():
            if sym.name and sym["st_info"]["type"] in ("STT_FUNC", "STT_OBJECT"):
                symbols.append({"name": sym.name, "address": sym["st_value"], "size": sym["st_size"]})
    return {"entry": elf["e_entry"], "machine": elf["e_machine"], "segments": _merge(segments),
            "symbols": symbols}


def analyse(data: bytes, filename: str, load_address: int = 0):
    fmt = detect_format(data, filename)
    if fmt == "ELF":
        info = parse_elf(data)
    elif fmt == "HEX":
        info = {"entry": None, "machine": None, "segments": parse_hex(data), "symbols": []}
    elif fmt == "SREC":
        info = {"entry": None, "machine": None, "segments": parse_srec(data), "symbols": []}
    else:
        info = {"entry": None, "machine": None, "segments": [(load_address, data)], "symbols": []}
    info["format"] = fmt
    info["size"] = sum(len(p) for _, p in info["segments"])
    info["segments_summary"] = [{"address": a, "size": len(p)} for a, p in info["segments"]]
    return info


class BinaryStore:
    def __init__(self, root: Path = FIRMWARE_DIR):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def add(self, filename: str, data: bytes, load_address: int = 0):
        info = analyse(data, filename, load_address)
        bin_id = uuid.uuid4().hex[:8]
        folder = self.root / bin_id
        folder.mkdir(parents=True)
        safe = Path(filename).name or "firmware.bin"
        (folder / safe).write_bytes(data)
        record = {"id": bin_id, "filename": safe, "path": str(folder / safe), "load_address": load_address,
                  "uploaded": datetime.now().isoformat(timespec="seconds"),
                  "format": info["format"], "size": info["size"], "entry": info["entry"],
                  "machine": info["machine"], "segments": info["segments_summary"],
                  "symbols": info["symbols"][:200], "symbol_count": len(info["symbols"])}
        (folder / "meta.json").write_text(json.dumps(record, indent=2))
        return record

    def get(self, bin_id):
        meta = self.root / bin_id / "meta.json"
        return json.loads(meta.read_text()) if meta.exists() else None

    def list(self):
        return [json.loads(p.read_text()) for p in sorted(self.root.glob("*/meta.json"))]
