#!/usr/bin/env python3
"""
qemu_simulation.py — Co-simulation: QEMU vECU + Python bus simulation.

Launches the cruise_control QEMU ELF in QEMU (Cortex-M4 olimex-stm32-h405),
captures its semihosting/UART output, and simultaneously runs the Python bus
simulation to represent the remaining ECUs (BCM, SteeringController, HeadUnit,
InstrumentCluster) and display results in the terminal.

The QEMU binary contains only the CruiseControl ECU code.
All other ECUs are simulated in Python and their signals are logged.

Usage:
    python3 qemu_simulation.py                     # auto-locate ELF
    python3 qemu_simulation.py --elf path/to.elf   # explicit ELF
    python3 qemu_simulation.py --steps 1000        # steps for Python sim

The QEMU output (printf from InstrumentCluster.c) is captured and shown
alongside the Python model's trace.
"""
from __future__ import annotations
import argparse
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '05_model'))
from cc_model import CanBus, CruiseControl, SteeringController, BodyControl, HeadUnit
from simulation import run as run_python_sim, BusLogger, SimSnapshot

DEFAULT_ELF = os.path.join(
    os.path.dirname(__file__), '..', '09_vecu', 'cc_usecase_qemu.elf'
)
QEMU_BIN = 'qemu-system-arm'
QEMU_MACHINE = 'olimex-stm32-h405'


def _find_elf(hint: str | None) -> str | None:
    candidates = [hint, DEFAULT_ELF]
    for c in candidates:
        if c and os.path.isfile(c):
            return os.path.realpath(c)
    return None


def launch_qemu(elf_path: str, timeout_s: float = 25.0) -> subprocess.Popen | None:
    """Launch QEMU with the vECU ELF. Returns the Popen object or None."""
    cmd = [
        QEMU_BIN,
        '-M', QEMU_MACHINE,
        '-kernel', elf_path,
        '-nographic',
        '-serial', 'stdio',
        '-monitor', 'null',
    ]
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        return proc
    except FileNotFoundError:
        print(f"[qemu] {QEMU_BIN} not found on PATH")
        return None


def _stream_qemu_output(proc: subprocess.Popen, lines: list[str], stop: threading.Event):
    """Read QEMU stdout in a background thread."""
    while not stop.is_set():
        line = proc.stdout.readline()
        if not line:
            break
        lines.append(line.rstrip())


def run_cosim(elf_path: str | None, steps: int, fast: bool, output_csv: str):
    # ── Python bus simulation (represents non-CC ECUs) ────────────────────
    print("=" * 60)
    print("  Cruise Control Co-Simulation")
    print("  Python model: BCM + SteeringController + HeadUnit + IC")
    if elf_path:
        print(f"  QEMU vECU:    {os.path.basename(elf_path)}")
    print("=" * 60)

    # ── Launch QEMU ───────────────────────────────────────────────────────
    qemu_proc   = None
    qemu_lines: list[str] = []
    qemu_stop   = threading.Event()

    if elf_path and os.path.isfile(elf_path):
        qemu_proc = launch_qemu(elf_path)
        if qemu_proc:
            t = threading.Thread(
                target=_stream_qemu_output,
                args=(qemu_proc, qemu_lines, qemu_stop),
                daemon=True
            )
            t.start()
            print(f"[qemu] Launched PID {qemu_proc.pid} — waiting 2 s for init...")
            time.sleep(2.0)
    else:
        print("[qemu] No ELF found — running Python-only simulation")

    # ── Python simulation ─────────────────────────────────────────────────
    log = run_python_sim(
        steps=steps,
        fast=fast,
        headless=False,
        output_csv=output_csv,
    )

    # ── Stop QEMU ─────────────────────────────────────────────────────────
    if qemu_proc:
        qemu_stop.set()
        qemu_proc.terminate()
        try:
            qemu_proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            qemu_proc.kill()
        print(f"\n[qemu] QEMU stopped")

    # ── Show QEMU output ──────────────────────────────────────────────────
    if qemu_lines:
        print("\n[qemu] vECU serial output (last 20 lines):")
        for line in qemu_lines[-20:]:
            print(f"  │ {line}")
    elif qemu_proc:
        # Check stderr for diagnostics
        stderr = qemu_proc.stderr.read()
        if stderr:
            diag = [l for l in stderr.splitlines()
                    if 'error' in l.lower() or 'failed' in l.lower()][:5]
            if diag:
                print("[qemu] diagnostics:", " | ".join(diag))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CC co-simulation: QEMU vECU + Python bus")
    parser.add_argument("--elf",      default=None,              help="path to QEMU ELF")
    parser.add_argument("--steps",    type=int, default=2000,    help="Python sim steps")
    parser.add_argument("--fast",     action="store_true",       help="10x speed")
    parser.add_argument("--csv",      default="cosim_log.csv",   help="output CSV")
    args = parser.parse_args()

    elf = _find_elf(args.elf)
    run_cosim(elf_path=elf, steps=args.steps, fast=args.fast, output_csv=args.csv)
