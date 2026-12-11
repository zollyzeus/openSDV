#!/usr/bin/env python3
"""
ic_signal_sim.py — virtual node that broadcasts all IC cluster CAN/LIN signals
on vcan0 to drive the IC vECU simulation.

Simulates: PowertrainSim + BodyControl + CruiseControl signal sources.
Covers VF-001 to VF-100 signal database (ic_signals/ic_cluster.dbc).

Usage:
    python3 ic_signal_sim.py [--scenario idle|cruise|all_warnings|shutdown]
    python3 ic_signal_sim.py --interactive   # read from stdin JSON commands
"""
from __future__ import annotations
import argparse
import json
import math
import struct
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Dict

try:
    import can
    CAN_AVAILABLE = True
except ImportError:
    CAN_AVAILABLE = False
    print("[WARN] python-can not installed; running in dry-run mode", file=sys.stderr)

IFACE = "vcan0"
CYCLE_FAST_S  = 0.010   # 10 ms
CYCLE_SLOW_S  = 0.100   # 100 ms
CYCLE_VSLOW_S = 1.000   # 1 s

# ─── Message IDs (from ic_cluster.dbc) ───────────────────────────────────────
CAN_ID_ENGINE    = 0x0C0   # RPM, coolant, oil
CAN_ID_SPEED     = 0x1A0   # Vehicle speed, wheel speeds
CAN_ID_POWERTRAIN= 0x1D0   # Gear, shift, fuel consumption avg
CAN_ID_BODY      = 0x2A0   # Fuel, batt, ambient, odometer
CAN_ID_SAFETY    = 0x150   # ABS, ESC, SRS, brake, parking
CAN_ID_TPMS      = 0x380   # Tire pressures
CAN_ID_CC        = 0x1B0   # Cruise control
CAN_ID_POWER     = 0x510   # Power mode / ignition
CAN_ID_WARNING   = 0x560   # Warning manager (IC output)
CAN_ID_BODY_CFG  = 0x280   # Drive mode, MIL, theme
CAN_ID_EV_CHARGE = 0x600   # EV charge management (SoC, charge state, regen)


@dataclass
class VehicleState:
    # Powertrain
    vehicle_speed_kph: float = 0.0
    engine_rpm:        float = 800.0
    gear:              int   = 0        # 0=P,1=R,2=N,3=D
    coolant_temp_c:    float = 20.0
    oil_level:         int   = 0        # 0=OK,1=Low,2=Min
    oil_pressure_mbar: float = 400.0
    fuel_pct:          float = 75.0
    batt_mv:           int   = 14200
    dist_to_empty_km:  float = 350.0
    odometer_km:       float = 12345.0

    # Safety
    abs_fault:     bool = False
    esc_active:    bool = False
    srs_fault:     bool = False
    airbag_en:     bool = True
    brake_fault:   bool = False
    parking_brake: bool = False

    # Tire pressures (kPa)
    tire_fl: int = 220
    tire_fr: int = 220
    tire_rl: int = 220
    tire_rr: int = 220

    # Body / lights (via LIN→CAN gateway)
    turn_left:  bool = False
    turn_right: bool = False
    hazard:     bool = False
    high_beam:  bool = False
    low_beam:   bool = False
    door_fl:    bool = False
    door_fr:    bool = False
    seatbelt_d: bool = False   # True = unbelted

    # Cruise control
    cc_active:   bool  = False
    cc_set_speed: float = 100.0
    cc_state:    int   = 0

    # Power
    power_mode: int = 2    # 2=IGN

    # ADAS
    lka_active: bool = False
    ldw_left:   bool = False
    ldw_right:  bool = False
    fcw_warn:   bool = False
    aeb_active: bool = False
    bsd_left:   bool = False
    bsd_right:  bool = False

    # Drive mode / MIL
    drive_mode: int  = 0    # 0=Normal
    mil:        bool = False

    # EV / PHEV propulsion (fed to ZonalCtrl_A → ChargeManagement 0x010B)
    soc_pct:          float = 80.0   # 0–100 %
    charge_state:     int   = 0      # 0=Idle,1=AC,2=AC_L2,3=DC,4=V2G,5=Fault
    charge_power_w:   int   = 0      # W
    charge_eta_s:     int   = 0      # s remaining to target SoC
    hv_temp_c:        float = 25.0   # °C
    ev_ready:         bool  = True
    hv_interlock_ok:  bool  = True
    regen_power_w:    int   = 0      # signed W (pos=regen, neg=traction)
    erange_km:        float = 350.0  # km
    motor_power_w:    int   = 0      # W traction draw
    aux_load_w:       int   = 800    # W ancillary


def _pack_speed(state: VehicleState) -> bytes:
    spd = int(state.vehicle_speed_kph / 0.01) & 0xFFFF
    ws  = spd  # simplified: all wheels same
    return struct.pack(">HHH H", spd, ws, ws, 0)


def _pack_engine(state: VehicleState) -> bytes:
    rpm   = int(state.engine_rpm / 0.25) & 0xFFFF
    ct    = int(state.coolant_temp_c + 40) & 0xFF
    op    = int(state.oil_pressure_mbar / 4) & 0xFF
    fc    = int(10.0 / 0.01) & 0xFFFF   # 10 L/100km instantaneous
    return struct.pack(">H H BB H", rpm, fc, ct, op, 0)


def _pack_powertrain(state: VehicleState) -> bytes:
    gear_raw = (state.gear & 0xF) | (((3 + state.gear) & 0xF) << 4)  # gear + shift pos nibbles
    avg_fc   = int(8.5 / 0.01) & 0xFFFF
    return struct.pack(">B B H 4s", gear_raw, 0, avg_fc, b'\x00\x00\x00\x00')


def _pack_body(state: VehicleState) -> bytes:
    fuel = int(state.fuel_pct / 0.4) & 0xFF
    dte  = int(state.dist_to_empty_km / 0.1) & 0xFFFF
    batt = state.batt_mv & 0xFFFF
    at   = int(state.coolant_temp_c * 0.5 + 40) & 0xFF  # crude ambient approx
    return struct.pack(">BB H H B B", fuel, fuel, dte, batt, at, 0)


def _pack_safety(state: VehicleState) -> bytes:
    b0 = ((1 if state.abs_fault else 0)
        | ((1 if state.esc_active else 0) << 2)
        | ((1 if state.srs_fault else 0) << 4)
        | ((1 if state.airbag_en else 0) << 6))
    b1 = ((1 if state.brake_fault else 0)
        | ((1 if state.parking_brake else 0) << 2))
    return bytes([b0, b1, 0, 0, 0, 0, 0, 0])


def _pack_tpms(state: VehicleState) -> bytes:
    return bytes([
        state.tire_fl // 4,
        state.tire_fr // 4,
        state.tire_rl // 4,
        state.tire_rr // 4,
        0, 0, 0, 0
    ])


def _pack_cc(state: VehicleState) -> bytes:
    b0 = 1 if state.cc_active else 0
    return bytes([b0, int(state.cc_set_speed) & 0xFF, state.cc_state & 0x0F, 0, 0, 0, 0, 0])


def _pack_power(state: VehicleState) -> bytes:
    return bytes([state.power_mode & 0x0F, 1, 0, 0, 0, 0, 0, 0])


def _pack_charge_mgmt(state: VehicleState) -> bytes:
    """Pack ChargeManagement event payload for SOME/IP 0x010B (200 ms)."""
    flags = ((1 if state.ev_ready        else 0)
           | (1 if state.hv_interlock_ok else 0) << 1
           | (1 if state.charge_state > 0 else 0) << 2)
    soc_raw  = max(0, min(100, int(state.soc_pct))) & 0xFF
    hv_temp  = int(state.hv_temp_c) & 0x7F
    regen_hi = (state.regen_power_w >> 8) & 0xFF
    regen_lo = state.regen_power_w & 0xFF
    er_hi    = (int(state.erange_km) >> 8) & 0xFF
    er_lo    = int(state.erange_km) & 0xFF
    return bytes([
        state.charge_state & 0xFF,
        (state.charge_power_w >> 24) & 0xFF,
        (state.charge_power_w >> 16) & 0xFF,
        (state.charge_power_w >>  8) & 0xFF,
        (state.charge_power_w      ) & 0xFF,
        (state.charge_eta_s >> 24) & 0xFF,
        (state.charge_eta_s >> 16) & 0xFF,
        (state.charge_eta_s >>  8) & 0xFF,
        (state.charge_eta_s      ) & 0xFF,
        flags, soc_raw, hv_temp,
        regen_hi, regen_lo,
        er_hi, er_lo,
        (state.motor_power_w >> 8) & 0xFF,
        (state.motor_power_w     ) & 0xFF,
        0, 0,  # aux_load placeholder
    ])


def _pack_body_cfg(state: VehicleState) -> bytes:
    b0 = (state.drive_mode & 0xF) | ((1 if state.mil else 0) << 4)
    return bytes([b0, 0, 0, 0, 0, 0, 0, 0])


# ─── Scenarios ────────────────────────────────────────────────────────────────
SCENARIOS: Dict[str, dict] = {
    "idle": {"vehicle_speed_kph": 0.0, "engine_rpm": 800.0, "gear": 0,
             "power_mode": 2},
    "cruise_80": {"vehicle_speed_kph": 80.0, "engine_rpm": 2200.0, "gear": 3,
                  "power_mode": 3},
    "cruise_120": {"vehicle_speed_kph": 120.0, "engine_rpm": 3000.0, "gear": 3,
                   "power_mode": 3, "cc_active": True, "cc_set_speed": 120.0},
    "all_warnings": {
        "abs_fault": True, "srs_fault": True, "mil": True,
        "fuel_pct": 5.0, "oil_level": 2, "coolant_temp_c": 118.0,
        "batt_mv": 10800, "seatbelt_d": True, "parking_brake": True,
        "tire_fl": 160, "power_mode": 3,
    },
    "shutdown": {"power_mode": 0},

    # EV scenarios
    "ev_drive": {
        "vehicle_speed_kph": 90.0, "engine_rpm": 0.0, "gear": 3, "power_mode": 3,
        "soc_pct": 85.0, "charge_state": 0, "charge_power_w": 0, "charge_eta_s": 0,
        "ev_ready": True, "hv_interlock_ok": True, "motor_power_w": 18000,
        "regen_power_w": 0, "erange_km": 290.0, "hv_temp_c": 35.0,
    },
    "ev_charge": {
        "vehicle_speed_kph": 0.0, "engine_rpm": 0.0, "gear": 0, "power_mode": 2,
        "soc_pct": 20.0, "charge_state": 2, "charge_power_w": 11000,
        "charge_eta_s": 5400, "ev_ready": False, "hv_interlock_ok": True,
        "hv_temp_c": 28.0, "erange_km": 70.0, "motor_power_w": 0,
    },
    "ev_thermal": {
        "vehicle_speed_kph": 0.0, "engine_rpm": 0.0, "gear": 0, "power_mode": 2,
        "soc_pct": 45.0, "charge_state": 5, "ev_ready": False,
        "hv_interlock_ok": True, "hv_temp_c": 98.0, "erange_km": 155.0,
        "charge_power_w": 0, "charge_eta_s": 0, "motor_power_w": 0,
    },
}


class ICSignalSim:
    def __init__(self, iface: str = IFACE, dry_run: bool = False):
        self.state = VehicleState()
        self.dry_run = dry_run
        self._stop = threading.Event()
        if not dry_run and CAN_AVAILABLE:
            self.bus = can.interface.Bus(iface, bustype="socketcan")
        else:
            self.bus = None

    def apply_scenario(self, name: str) -> None:
        s = SCENARIOS.get(name, {})
        for k, v in s.items():
            if hasattr(self.state, k):
                setattr(self.state, k, v)
        print(f"[sim] scenario applied: {name}")

    def apply_dict(self, d: dict) -> None:
        for k, v in d.items():
            if hasattr(self.state, k):
                setattr(self.state, k, v)

    def _send(self, arb_id: int, data: bytes) -> None:
        if self.bus:
            self.bus.send(can.Message(arbitration_id=arb_id,
                                      data=data, is_extended_id=False))
        else:
            print(f"  CAN {arb_id:#05x}: {data.hex()}")

    def _simulate_physics(self, dt: float) -> None:
        """Simple physics: coolant warms up, fuel drains, EV SoC tracks energy."""
        s = self.state
        if s.power_mode >= 2:  # engine/HV on
            # coolant approaches 90°C
            diff = 90.0 - s.coolant_temp_c
            s.coolant_temp_c += diff * dt * 0.05
            # fuel drains at ~8 L/100km (ICE contribution)
            if s.vehicle_speed_kph > 1.0 and s.engine_rpm > 500:
                consumed_L = (8.0 / 100.0) * (s.vehicle_speed_kph * dt / 3600.0)
                tank_L = s.fuel_pct * 0.5  # 50 L tank
                tank_L = max(0.0, tank_L - consumed_L)
                s.fuel_pct = tank_L / 0.5
                s.odometer_km += s.vehicle_speed_kph * dt / 3600.0

        # EV physics (runs even when engine_rpm == 0)
        if s.ev_ready:
            # SoC drain from motor traction
            if s.motor_power_w > 0 and s.vehicle_speed_kph > 0.5:
                # Wh drawn per tick; 50 kWh usable pack (SoC 0–100 = 500 Wh/%)
                wh_drawn = (s.motor_power_w / 3600.0) * dt
                s.soc_pct = max(0.0, s.soc_pct - wh_drawn / 500.0)
                s.odometer_km += s.vehicle_speed_kph * dt / 3600.0

            # SoC recovery from regen braking
            if s.regen_power_w > 0:
                wh_regen = (s.regen_power_w / 3600.0) * dt * 0.92  # 92 % round-trip
                s.soc_pct = min(100.0, s.soc_pct + wh_regen / 500.0)

            # SoC recovery from charging
            if s.charge_state in (1, 2, 3) and s.charge_power_w > 0:
                wh_charged = (s.charge_power_w / 3600.0) * dt * 0.95
                s.soc_pct = min(100.0, s.soc_pct + wh_charged / 500.0)
                if s.charge_eta_s > 0:
                    s.charge_eta_s = max(0, s.charge_eta_s - int(dt))

            # eRange proportional to SoC (350 km at 100 %)
            s.erange_km = s.soc_pct * 3.5

            # HV thermal: ramp toward ambient+10 when idle, toward 60°C under load
            target_t = 35.0 + (s.motor_power_w / 50000.0) * 25.0
            if s.charge_state in (1, 2, 3):
                target_t = max(target_t, 40.0)
            s.hv_temp_c += (target_t - s.hv_temp_c) * dt * 0.02

    def run(self, duration_s: float = -1.0) -> None:
        t_start = time.monotonic()
        tick_fast = 0
        tick_slow = 0
        print(f"[sim] starting IC signal simulation on {IFACE}")

        while not self._stop.is_set():
            t0 = time.monotonic()
            self._simulate_physics(CYCLE_FAST_S)

            # 10 ms fast signals
            self._send(CAN_ID_SPEED,    _pack_speed(self.state))
            self._send(CAN_ID_ENGINE,   _pack_engine(self.state))
            self._send(CAN_ID_SAFETY,   _pack_safety(self.state))
            self._send(CAN_ID_CC,       _pack_cc(self.state))
            self._send(CAN_ID_POWER,    _pack_power(self.state))
            tick_fast += 1

            # 100 ms slow signals
            if tick_fast % 10 == 0:
                self._send(CAN_ID_BODY,     _pack_body(self.state))
                self._send(CAN_ID_TPMS,     _pack_tpms(self.state))
                self._send(CAN_ID_BODY_CFG, _pack_body_cfg(self.state))
                self._send(CAN_ID_POWERTRAIN, _pack_powertrain(self.state))
                tick_slow += 1

            # 200 ms EV charge management (CAN DLC≤8: soc + charge_state + flags only)
            if tick_fast % 20 == 0:
                self._send(CAN_ID_EV_CHARGE, _pack_charge_mgmt(self.state)[:8])

            # check duration
            if duration_s > 0 and (time.monotonic() - t_start) >= duration_s:
                break

            elapsed = time.monotonic() - t0
            sleep = CYCLE_FAST_S - elapsed
            if sleep > 0:
                time.sleep(sleep)

        print(f"[sim] stopped after {tick_fast} fast ticks, {tick_slow} slow ticks")

    def stop(self) -> None:
        self._stop.set()


def main() -> None:
    ap = argparse.ArgumentParser(description="IC cluster signal simulator")
    ap.add_argument("--scenario", default="idle",
                    choices=list(SCENARIOS.keys()) + ["interactive"],
                    help="Start scenario (ev_drive/ev_charge/ev_thermal for EV)")
    ap.add_argument("--duration", type=float, default=-1.0,
                    help="Run for N seconds then stop (-1 = forever)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Print CAN frames to stdout without sending")
    args = ap.parse_args()

    sim = ICSignalSim(dry_run=args.dry_run)

    if args.scenario == "interactive":
        def _input_loop():
            print("[sim] interactive mode: send JSON dict to update state, e.g. {\"vehicle_speed_kph\": 120}")
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    continue
                try:
                    sim.apply_dict(json.loads(line))
                except json.JSONDecodeError as e:
                    print(f"[sim] JSON error: {e}")
        t = threading.Thread(target=_input_loop, daemon=True)
        t.start()
    else:
        sim.apply_scenario(args.scenario)

    try:
        sim.run(duration_s=args.duration)
    except KeyboardInterrupt:
        sim.stop()


if __name__ == "__main__":
    main()
