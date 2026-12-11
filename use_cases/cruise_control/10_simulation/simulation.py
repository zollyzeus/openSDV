#!/usr/bin/env python3
"""
simulation.py — Cruise Control virtual bus simulation with terminal display.

Runs the full 5-ECU simulation at real-time (or accelerated) speed.
Displays an animated instrument cluster in the terminal using ANSI escape codes.

Usage:
    python3 simulation.py               # real-time, 1x speed
    python3 simulation.py --fast        # 10x speed
    python3 simulation.py --headless    # no display, dump CSV at end
    python3 simulation.py --steps 3000  # run N 10ms steps (default 2000)

Output:
    - Live terminal IC display while running
    - simulation_log.csv at the end
"""
from __future__ import annotations
import sys
import os
import time
import argparse
import csv
import shutil

# locate the model
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '05_model'))
from cc_model import (
    CanBus, CruiseControl, SteeringController, BodyControl, HeadUnit,
    CcState, CcWarn, SimSnapshot
)


# ── ANSI helpers ─────────────────────────────────────────────────────────────

RESET  = "\033[0m"
BOLD   = "\033[1m"
RED    = "\033[31m"
GREEN  = "\033[32m"
YELLOW = "\033[33m"
CYAN   = "\033[36m"
WHITE  = "\033[37m"
CLEAR  = "\033[2J\033[H"


def _bar(value: float, max_val: float, width: int = 20, color: str = GREEN) -> str:
    filled = int(round(value / max_val * width)) if max_val > 0 else 0
    filled = max(0, min(filled, width))
    return color + "█" * filled + RESET + "░" * (width - filled)


STATE_COLOR = {
    CcState.INACTIVE: WHITE,
    CcState.ACTIVE:   GREEN,
    CcState.OVERRIDE: YELLOW,
    CcState.FAULT:    RED,
    CcState.RESUME:   CYAN,
}


def render_display(snap: SimSnapshot, t_ms: float, term_width: int = 60) -> str:
    cc_color  = STATE_COLOR.get(snap.cc_state, WHITE)
    warn_line = ""
    if snap.warn == CcWarn.SATURATION:
        warn_line = f"  {RED}⚠  PID SATURATED{RESET}"
    elif snap.warn != CcWarn.NONE:
        warn_line = f"  {YELLOW}⚠  WARNING {snap.warn.name}{RESET}"

    spd_bar  = _bar(snap.actual_spd, 200.0, width=24, color=CYAN)
    set_disp = f"{snap.set_speed:3.0f} km/h" if snap.cc_state in (
        CcState.ACTIVE, CcState.RESUME) else "  ---   "

    lines = [
        CLEAR,
        f"{BOLD}{'═' * 56}{RESET}",
        f"{BOLD}  🚗  CRUISE CONTROL VIRTUAL INSTRUMENT CLUSTER{RESET}",
        f"{'═' * 56}",
        f"  Time           : {t_ms/1000:6.2f} s",
        f"",
        f"  Actual Speed   : {BOLD}{CYAN}{snap.actual_spd:6.1f} km/h{RESET}",
        f"  Speed Bar      : {spd_bar} {snap.actual_spd:.0f}",
        f"",
        f"  ── Cruise Control ───────────────────────────────",
        f"  State          : {cc_color}{BOLD}{snap.cc_state.name:<10}{RESET}",
        f"  Set Speed      : {BOLD}{set_disp}{RESET}",
        f"  Brake          : {'🔴 PRESSED' if snap.brake else '⚪ released'}",
    ]
    if warn_line:
        lines.append(warn_line)
    else:
        lines.append("")
    lines += [
        f"",
        f"{'═' * 56}",
        f"  Press Ctrl-C to stop.",
    ]
    return "\n".join(lines)


# ── CAN bus event log ────────────────────────────────────────────────────────

class BusLogger:
    def __init__(self):
        self.events: list[dict] = []
        self._prev_state = None
        self._prev_brake = None

    def sample(self, snap: SimSnapshot):
        events = []
        if snap.cc_state != self._prev_state:
            events.append({
                "t_ms": snap.t_ms,
                "event": f"CC_STATE → {snap.cc_state.name}",
                "set_speed": snap.set_speed,
                "actual_speed": snap.actual_spd,
            })
            self._prev_state = snap.cc_state
        if snap.brake != self._prev_brake:
            events.append({
                "t_ms": snap.t_ms,
                "event": f"BRAKE → {'PRESSED' if snap.brake else 'released'}",
                "set_speed": snap.set_speed,
                "actual_speed": snap.actual_spd,
            })
            self._prev_brake = snap.brake
        self.events.extend(events)
        return events


# ── Main simulation loop ─────────────────────────────────────────────────────

def run(steps: int, fast: bool, headless: bool, output_csv: str, trace: bool = False):
    bus = CanBus()
    cc  = CruiseControl(bus)
    sc  = SteeringController(bus)
    bcm = BodyControl(bus)
    hu  = HeadUnit(bus)

    log:    list[SimSnapshot] = []
    logger  = BusLogger()
    dt_real = 0.010 / (10.0 if fast else 1.0)  # wall-clock seconds per step

    term_width = shutil.get_terminal_size(fallback=(80, 24)).columns

    try:
        for i in range(steps):
            t0 = time.monotonic()

            # 10 ms tasks
            bcm.run()
            sc.run()
            cc.run()
            # 100 ms task
            if i % 10 == 0:
                hu.run()

            snap = SimSnapshot(
                t_ms        = i * 10.0,
                vehicle_spd = bus.vehicle_speed,
                actual_spd  = bus.actual_speed,
                cc_state    = bus.cc_state,
                set_speed   = bus.cc_set_speed,
                brake       = bus.brake_pedal,
                warn        = bus.cc_warning,
            )
            log.append(snap)
            logger.sample(snap)

            if not headless and i % 5 == 0:  # refresh every 50 ms
                print(render_display(snap, snap.t_ms, term_width), end="", flush=True)

            if trace:
                new_events = logger.events[len(logger.events):]  # already sampled above
                # print IC frame every 500 ms in trace mode
                if i % 50 == 0:
                    bc = GREEN if snap.cc_state == CcState.ACTIVE else \
                         YELLOW if snap.cc_state == CcState.OVERRIDE else \
                         RED if snap.cc_state == CcState.FAULT else WHITE
                    spd_bar = "█" * int(snap.actual_spd / 200 * 20) + "░" * (20 - int(snap.actual_spd / 200 * 20))
                    brk = f"{RED}BRK{RESET}" if snap.brake else "   "
                    print(
                        f"  {CYAN}{snap.t_ms/1000:6.2f}s{RESET}  "
                        f"vspd={snap.vehicle_spd:5.1f}  aspd={snap.actual_spd:5.1f}  "
                        f"[{spd_bar}]  "
                        f"state={bc}{snap.cc_state.name:<8}{RESET}  "
                        f"set={snap.set_speed:3.0f}  {brk}",
                        flush=True
                    )

            # pace to real time
            elapsed = time.monotonic() - t0
            if elapsed < dt_real:
                time.sleep(dt_real - elapsed)

    except KeyboardInterrupt:
        pass

    # ── Post-run summary ──────────────────────────────────────────────────────
    if not headless:
        print(f"\n{RESET}")

    print(f"\n{'═'*56}")
    print(f"  Simulation complete: {len(log)} steps × 10 ms = {len(log)*10/1000:.1f} s")
    print(f"\n  CAN Bus Event Log:")
    for ev in logger.events:
        print(f"    {ev['t_ms']:7.0f} ms  {ev['event']:<30}  spd={ev['actual_speed']:5.1f} km/h")

    # ── CSV output ────────────────────────────────────────────────────────────
    if output_csv:
        with open(output_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t_ms", "vehicle_spd_kmh", "actual_spd_kmh",
                        "cc_state", "set_speed_kmh", "brake", "warn"])
            for s in log:
                w.writerow([s.t_ms, s.vehicle_spd, s.actual_spd,
                            s.cc_state.name, s.set_speed, s.brake, s.warn.name])
        print(f"\n  Saved: {output_csv}")
    print(f"{'═'*56}\n")

    return log


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cruise Control virtual simulation")
    parser.add_argument("--steps",    type=int, default=2000, help="simulation steps (10ms each)")
    parser.add_argument("--fast",     action="store_true",    help="10x speed")
    parser.add_argument("--headless", action="store_true",    help="no display")
    parser.add_argument("--csv",      default="simulation_log.csv", help="output CSV path")
    parser.add_argument("--trace",    action="store_true",          help="scrolling CAN-trace output (no ANSI clear)")
    args = parser.parse_args()

    run(steps=args.steps, fast=args.fast, headless=args.headless, output_csv=args.csv, trace=args.trace)
