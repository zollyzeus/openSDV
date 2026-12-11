"""
cc_model.py — Python reference model for the Cruise Control system.

Mirrors the C implementation exactly so unit tests can compare outputs.
Run standalone to see a simulation trace:
    python3 cc_model.py
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum
from typing import List, Tuple


class CcState(IntEnum):
    INACTIVE = 0
    ACTIVE   = 1
    OVERRIDE = 2
    FAULT    = 3
    RESUME   = 4


class CcHmiCmd(IntEnum):
    NOP    = 0
    SET    = 1
    RESUME = 2
    CANCEL = 3
    ACCEL  = 4
    DECEL  = 5


class CcWarn(IntEnum):
    NONE        = 0
    SATURATION  = 1
    SPEED_ERROR = 2
    FAULT       = 3


# ── CAN bus shared state ──────────────────────────────────────────────────────

@dataclass
class CanBus:
    vehicle_speed: float = 0.0   # km/h
    brake_pedal:   int   = 0
    cc_active:     int   = 0
    cc_set_speed:  float = 0.0   # km/h
    cc_state:      CcState = CcState.INACTIVE
    cc_warning:    CcWarn  = CcWarn.NONE
    hmi_command:   CcHmiCmd = CcHmiCmd.NOP
    hmi_set_speed: float = 0.0
    actual_speed:  float = 0.0   # km/h
    ic_cc_state:   CcState = CcState.INACTIVE
    ic_set_speed:  float = 0.0
    ic_actual_speed: float = 0.0
    ic_warning:    CcWarn  = CcWarn.NONE


# ── CruiseControl model ───────────────────────────────────────────────────────

class CruiseControl:
    KP, KI, KD = 0.8, 0.05, 0.10
    DT = 0.01
    INTEGRAL_MAX = 50.0
    SAT_WARN_TICKS = 20
    SPEED_MIN = 30.0
    SPEED_MAX = 200.0
    SPEED_DEACT = 25.0

    def __init__(self, bus: CanBus):
        self.bus = bus
        self.state        = CcState.INACTIVE
        self.set_speed    = 0.0
        self.integral     = 0.0
        self.prev_error   = 0.0
        self.pid_output   = 0.0
        self.sat_ticks    = 0
        self.last_hmi     = CcHmiCmd.NOP

    def _pid(self, setpoint: float, measured: float) -> float:
        error = setpoint - measured
        deriv = (error - self.prev_error) / self.DT
        self.integral += error * self.DT
        self.integral = max(min(self.integral, self.INTEGRAL_MAX), -self.INTEGRAL_MAX)
        self.prev_error = error
        return self.KP * error + self.KI * self.integral + self.KD * deriv

    def run(self) -> None:
        v    = self.bus.vehicle_speed
        brk  = self.bus.brake_pedal
        cmd  = self.bus.hmi_command
        spd  = self.bus.hmi_set_speed

        # Deactivation
        if self.state == CcState.ACTIVE:
            if brk or v < self.SPEED_DEACT:
                self.state     = CcState.OVERRIDE
                self.integral  = 0.0

        # HMI edge-detect
        if cmd != self.last_hmi:
            self.last_hmi = cmd
            if cmd == CcHmiCmd.SET:
                if self.SPEED_MIN <= v <= self.SPEED_MAX:
                    self.set_speed = spd if spd > 0 else v
                    self.state     = CcState.ACTIVE
                    self.integral  = 0.0
                    self.prev_error = 0.0
            elif cmd == CcHmiCmd.RESUME:
                if self.state == CcState.OVERRIDE and self.set_speed > 0 and v >= self.SPEED_MIN:
                    self.state    = CcState.ACTIVE
                    self.integral = 0.0
            elif cmd == CcHmiCmd.CANCEL:
                self.state    = CcState.INACTIVE
                self.integral = 0.0
            elif cmd == CcHmiCmd.ACCEL:
                if self.state == CcState.ACTIVE and self.set_speed < self.SPEED_MAX:
                    self.set_speed += 5.0
            elif cmd == CcHmiCmd.DECEL:
                if self.state == CcState.ACTIVE and self.set_speed > self.SPEED_MIN:
                    self.set_speed -= 5.0

        # PID
        warn = CcWarn.NONE
        if self.state == CcState.ACTIVE:
            self.pid_output = self._pid(self.set_speed, v)
            if abs(self.pid_output) > 100.0:
                self.sat_ticks += 1
                if self.sat_ticks >= self.SAT_WARN_TICKS:
                    warn = CcWarn.SATURATION
            else:
                self.sat_ticks = 0
        else:
            self.pid_output = 0.0
            self.sat_ticks  = 0

        # Write outputs
        self.bus.cc_active    = 1 if self.state == CcState.ACTIVE else 0
        self.bus.cc_set_speed = self.set_speed
        self.bus.cc_state     = self.state
        self.bus.cc_warning   = warn
        self.bus.ic_cc_state  = self.state
        self.bus.ic_set_speed = self.set_speed
        self.bus.ic_actual_speed = self.bus.actual_speed
        self.bus.ic_warning   = warn


# ── SteeringController model ──────────────────────────────────────────────────

class SteeringController:
    DT       = 0.01
    LAG_TAU  = 0.05
    MASS_EQ  = 1500.0
    DRAG     = 0.03
    MAX_ACC  =  3.0
    MAX_DEC  = -6.0

    def __init__(self, bus: CanBus):
        self.bus       = bus
        self.speed_mps = bus.vehicle_speed / 3.6
        self.throttle  = 0.0

    def run(self) -> None:
        cc_act = self.bus.cc_active
        cc_sp  = self.bus.cc_set_speed
        brake  = self.bus.brake_pedal

        if brake:
            target = -80.0
        elif cc_act:
            v_kmh  = self.speed_mps * 3.6
            err    = cc_sp - v_kmh
            target = max(min(err * 2.0, 100.0), -100.0)
        else:
            target = 0.0

        alpha        = self.DT / (self.LAG_TAU + self.DT)
        self.throttle += alpha * (target - self.throttle)

        drag  = self.DRAG * self.speed_mps
        force = self.throttle * 0.01 * self.MASS_EQ * self.MAX_ACC
        accel = max(min(force / self.MASS_EQ - drag, self.MAX_ACC), self.MAX_DEC)

        self.speed_mps = max(0.0, self.speed_mps + accel * self.DT)
        self.bus.actual_speed = self.speed_mps * 3.6


# ── BodyControl model ─────────────────────────────────────────────────────────

class BodyControl:
    RAMP_END_TICK    = 800
    RAMP_SPEED_MAX   = 80.0
    BRAKE_START_TICK = 1500
    BRAKE_END_TICK   = 1600

    def __init__(self, bus: CanBus):
        self.bus       = bus
        self.tick      = 0
        self.sim_speed = 0.0

    def run(self) -> None:
        self.tick += 1
        brake = 1 if self.BRAKE_START_TICK <= self.tick < self.BRAKE_END_TICK else 0
        if self.tick <= self.RAMP_END_TICK:
            self.sim_speed = self.RAMP_SPEED_MAX * self.tick / self.RAMP_END_TICK
        else:
            self.sim_speed = self.bus.actual_speed
        if brake:
            self.sim_speed = max(0.0, self.sim_speed - 5.0)
        self.bus.vehicle_speed = self.sim_speed
        self.bus.brake_pedal   = brake


# ── HeadUnit model ────────────────────────────────────────────────────────────

SCRIPT: List[Tuple[int, CcHmiCmd, float]] = [
    (50,  CcHmiCmd.SET,    80.0),
    (100, CcHmiCmd.ACCEL,  0.0),
    (120, CcHmiCmd.DECEL,  0.0),
    (180, CcHmiCmd.CANCEL, 0.0),
]


class HeadUnit:
    def __init__(self, bus: CanBus):
        self.bus       = bus
        self.tick      = 0
        self.next_evt  = 0

    def run(self) -> None:
        self.tick += 1
        if self.next_evt < len(SCRIPT) and self.tick == SCRIPT[self.next_evt][0]:
            tick, cmd, spd = SCRIPT[self.next_evt]
            self.bus.hmi_command   = cmd
            self.bus.hmi_set_speed = spd
            self.next_evt += 1
        else:
            self.bus.hmi_command = CcHmiCmd.NOP


# ── Simulation runner ─────────────────────────────────────────────────────────

@dataclass
class SimSnapshot:
    t_ms:        float
    vehicle_spd: float
    actual_spd:  float
    cc_state:    CcState
    set_speed:   float
    brake:       int
    warn:        CcWarn


def run_simulation(steps: int = 2000, dt_ms: float = 10.0) -> List[SimSnapshot]:
    bus = CanBus()
    cc  = CruiseControl(bus)
    sc  = SteeringController(bus)
    bcm = BodyControl(bus)
    hu  = HeadUnit(bus)

    log: List[SimSnapshot] = []
    hu_tick = 0

    for i in range(steps):
        # 10 ms tasks
        bcm.run()
        sc.run()
        cc.run()
        # 100 ms task (HeadUnit every 10 CC ticks)
        if i % 10 == 0:
            hu.run()

        log.append(SimSnapshot(
            t_ms        = i * dt_ms,
            vehicle_spd = bus.vehicle_speed,
            actual_spd  = bus.actual_speed,
            cc_state    = bus.cc_state,
            set_speed   = bus.cc_set_speed,
            brake       = bus.brake_pedal,
            warn        = bus.cc_warning,
        ))
    return log


if __name__ == "__main__":
    log = run_simulation(steps=2000)
    print(f"{'t_ms':>7} {'vspd':>7} {'aspd':>7} {'state':<10} {'set':>5} {'brk':>4} {'warn':>5}")
    print("-" * 55)
    for s in log[::20]:  # print every 200 ms
        print(f"{s.t_ms:7.0f} {s.vehicle_spd:7.1f} {s.actual_spd:7.1f} "
              f"{s.cc_state.name:<10} {s.set_speed:5.0f} {s.brake:4d} {s.warn.name:>5}")
