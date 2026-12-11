#!/usr/bin/env python3
"""
run_cc_vecu_tricore.py — host-side bridge for the TriCore CruiseControl vECU.

QEMU's KIT_AURIX_TC277_TRB machine model has no UART or any other peripheral (verified against
both the upstream QEMU source and `info qtree` on the installed qemu-system-tricore binary), so
unlike the ARM926 cc_vecu this can't be driven over a UART text protocol. Instead this uses
GDB-RSP — the same mechanism opensdv/targets/vecu.py already uses for ADC/SPI/I2C/GPIO stimulus
on other QEMU/MCU targets — to read and write g_can_bus directly in guest memory while the CPU
runs free. Field byte offsets are read from the binary's own g_field_offsets table (see main.c)
rather than hardcoded, so this bridge never has to assume anything about TriCore struct padding.

Usage:
    python3 run_cc_vecu_tricore.py --elf cc_vecu_tricore.elf
"""
from __future__ import annotations
import argparse
import os
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, REPO_ROOT)

from opensdv.targets.gdbrsp import GdbClient  # noqa: E402

FIELD_NAMES = [
    "vehicle_speed", "brake_pedal", "cc_active", "cc_set_speed", "cc_state", "cc_warning",
    "hmi_command", "hmi_set_speed", "actual_speed", "ic_cc_state", "ic_set_speed",
    "ic_actual_speed", "ic_warning",
]
FIELD_SIZES = {
    "vehicle_speed": 2, "actual_speed": 2,  # uint16
}  # every other field is uint8 (1 byte)


def elf_symbol(elf_path, name):
    # Prefer the TriCore cross-nm if present; standard nm works equally well for symbol lookups.
    tricore_nm = os.environ.get("TRICORE_NM", os.path.expanduser("~/aurix-gcc/bin/tricore-elf-nm"))
    nm = tricore_nm if os.path.isfile(tricore_nm) else "nm"
    out = subprocess.run([nm, elf_path], capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == name:
            return int(parts[0], 16)
    raise KeyError(f"symbol {name!r} not found in {elf_path}")


class CcVecuTricoreBridge:
    """Reads/writes the TriCore CruiseControl vECU's g_can_bus fields by name over GDB-RSP."""

    def __init__(self, elf_path, gdb_host="127.0.0.1", gdb_port=1235):
        self.elf_path = elf_path
        self.gdb = GdbClient(gdb_host, gdb_port)
        self._offsets = {}
        self._base = None
        self._tick_addr = None

    def connect(self):
        self.gdb.connect()
        self.gdb.halt()
        self._base = elf_symbol(self.elf_path, "g_can_bus")
        table_addr = elf_symbol(self.elf_path, "g_field_offsets")
        self._tick_addr = elf_symbol(self.elf_path, "g_tick_count")
        raw = self.gdb.read_memory(table_addr, 4 * len(FIELD_NAMES))
        offsets = struct.unpack(f"<{len(FIELD_NAMES)}I", raw)
        self._offsets = dict(zip(FIELD_NAMES, offsets))
        # QEMU starts halted (-S) before main() has run at all; CanCom_Init() zeroes every
        # g_can_bus field on startup, so any write made before it runs would just be wiped.
        # Let the firmware get past init and into the main loop before writing scenario inputs.
        self.run_for(0.05)

    def _addr_size(self, field):
        return self._base + self._offsets[field], FIELD_SIZES.get(field, 1)

    def read_field(self, field):
        addr, size = self._addr_size(field)
        raw = self.gdb.read_memory(addr, size)
        return int.from_bytes(raw, "little")

    def write_field(self, field, value):
        addr, size = self._addr_size(field)
        self.gdb.write_memory(addr, int(value).to_bytes(size, "little"))

    def read_all(self):
        return {f: self.read_field(f) for f in FIELD_NAMES}

    def tick_count(self):
        return int.from_bytes(self.gdb.read_memory(self._tick_addr, 4), "little")

    def run_for(self, seconds):
        self.gdb.resume()
        time.sleep(seconds)
        self.gdb.halt()

    def close(self):
        self.gdb.close()


def main():
    ap = argparse.ArgumentParser(description="CruiseControl TriCore vECU host bridge demo")
    ap.add_argument("--elf", default=os.path.join(HERE, "cc_vecu_tricore.elf"))
    ap.add_argument("--gdb-port", type=int, default=1235)
    args = ap.parse_args()

    print(f"Connecting to QEMU GDB stub on 127.0.0.1:{args.gdb_port} ...")
    bridge = CcVecuTricoreBridge(args.elf, gdb_port=args.gdb_port)
    bridge.connect()
    print(f"g_can_bus at 0x{bridge._base:08x}, field offsets: {bridge._offsets}")

    print("\n-- Scenario: vehicle at 80 km/h, HMI SET -> expect CC to go ACTIVE --")
    bridge.write_field("vehicle_speed", 800)  # km/h * 10
    bridge.write_field("brake_pedal", 0)
    bridge.write_field("hmi_command", 1)      # CC_HMI_SET
    bridge.write_field("hmi_set_speed", 80)
    bridge.write_field("actual_speed", 790)
    t0 = bridge.tick_count()
    bridge.run_for(0.3)
    t1 = bridge.tick_count()
    state = bridge.read_all()
    print(f"ticks: {t0} -> {t1}")
    print(f"cc_active={state['cc_active']} cc_state={state['cc_state']} "
          f"cc_set_speed={state['cc_set_speed']}")

    print("\n-- Scenario: brake pressed -> expect CC to go OVERRIDE --")
    bridge.write_field("hmi_command", 0)      # NOP (don't re-trigger SET edge)
    bridge.write_field("brake_pedal", 1)
    bridge.run_for(0.3)
    state = bridge.read_all()
    print(f"cc_active={state['cc_active']} cc_state={state['cc_state']}")

    bridge.close()


if __name__ == "__main__":
    main()
