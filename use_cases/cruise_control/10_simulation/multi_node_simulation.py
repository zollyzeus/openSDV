#!/usr/bin/env python3
"""
multi_node_simulation.py — real multi-node cruise-control bus simulation.

Phase 2 of the openSDV roadmap: replaces simulation.py's single-process model (5 Python classes
sharing one in-memory CanBus struct) with a genuine multi-node network. BodyControl,
SteeringController and HeadUnit each run as their own opensdv.core.nodes.Node, each transmitting
and receiving real DBC-encoded CAN frames on a real SocketCAN channel (default vcan0) — not a
shared struct. The control algorithm each one runs is the same one 05_model/cc_model.py already
validated (ramp/brake profile, lag-filtered vehicle dynamics, the HMI command script), just
rewired to read/write real bus signals instead of one shared object.

CruiseControl and InstrumentCluster are deliberately NOT Python nodes here: in this architecture
they are the real embedded vECU binaries (09_vecu/cc_vecu, 09_vecu/ic_display) running inside
QEMU, bridged onto this same bus via opensdv.targets.vecu_can_bridge.VecuUartBridge — see
run_multi_node.sh, which boots both QEMU targets and wires their bridges before calling this
script. Running this script alone (no vECUs attached) still exercises a real 3-node network; it
just won't see a CC_Command or an IC_Display frame on the bus since nothing is producing them.

Usage:
    python3 multi_node_simulation.py [--channel vcan0] [--steps N] [--fast] [--csv OUT.csv]
"""
from __future__ import annotations
import argparse
import csv
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "02_network_db"))
DBC_PATH = os.path.join(os.path.dirname(__file__), "..", "02_network_db", "cruise_control.dbc")

from opensdv.core import can_io  # noqa: E402
from opensdv.core.dbc import decode as dbc_decode  # noqa: E402
from opensdv.core.dbc import parse as dbc_parse  # noqa: E402
from opensdv.core.nodes import NodeRegistry  # noqa: E402
from opensdv.core.rtsched import rt  # noqa: E402

# ── HeadUnit command script (ticks are 100ms HeadUnit-steps, same semantics as cc_model.py) ──
HU_SCRIPT = [
    (50, "SET", 80.0),
    (100, "ACCEL", 0.0),
    (120, "DECEL", 0.0),
    (180, "CANCEL", 0.0),
]
HU_CMD_CODE = {"NOP": 0, "SET": 1, "RESUME": 2, "CANCEL": 3, "ACCEL": 4, "DECEL": 5}


class BusMirror:
    """Background decoder of every loaded DBC message on `channel`, so the Python-modeled ECUs
    can read the latest value of a signal another node (Python or a real vECU bridge) published,
    without each one running its own duplicate RX loop."""

    def __init__(self, channel, messages_by_id):
        self.channel = channel
        self._messages_by_id = messages_by_id
        self.latest = {}  # (message_name, signal_name) -> value
        self._lock = threading.Lock()
        self._sock = None
        self._thread = None
        self._stop = None

    def get(self, message_name, signal_name, default=0.0):
        with self._lock:
            return self.latest.get((message_name, signal_name), default)

    def start(self):
        self._sock = can_io.open_socket(self.channel, recv_own=True, timeout=0.2)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="bus-mirror")
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                raw = self._sock.recv(can_io.RECV_SIZE)
            except TimeoutError:
                continue
            except OSError:
                return
            try:
                can_id, data = can_io.decode(raw)
            except Exception:
                continue
            msg = self._messages_by_id.get(can_id)
            if msg is None:
                continue
            values = dbc_decode(msg, data)
            with self._lock:
                for sig_name, val in values.items():
                    self.latest[(msg.name, sig_name)] = val

    def stop(self):
        if self._stop:
            self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)
        if self._sock:
            self._sock.close()


def load_resolver():
    messages_by_id = dbc_parse(open(DBC_PATH).read())
    by_name = {m.name: m for m in messages_by_id.values()}
    return messages_by_id, (lambda name: by_name.get(name))


def build_nodes(registry, headunit_tx=True):
    """Create the three Python-modeled ECU nodes, each with real DBC-driven periodic TX."""
    bodycontrol = registry.create(
        "BodyControl",
        tx_messages=[
            {"message": "VehicleSpeed", "signals": {"VehicleSpeed": 0.0}, "period_ms": 10},
            {"message": "BrakePedal",   "signals": {"BrakePedal": 0},     "period_ms": 10},
            # IC_Extended (RPM/gear/telltales) owned by BodyControl — values come from overrides.
            # SW-BCM-006 and the DBC give a 10 ms cycle.
            {"message": "IC_Extended",  "signals": {"EngineRPM": 0, "GearPos": 15, "TelltalesMask": 0},
             "period_ms": 10},
        ],
    )
    steering = registry.create(
        "SteeringController",
        tx_messages=[{"message": "ActualSpeed", "signals": {"ActualSpeed": 0.0}, "period_ms": 10}],
    )
    headunit = registry.create(
        "HeadUnit",
        # With headunit_tx=False the node exists but stays silent, so another writer (the HVAC hub
        # on the shared bus) is the only source of CC_HMI instead of competing with 100 ms NOPs.
        tx_messages=([{"message": "CC_HMI", "signals": {"CC_HMI_Command": 0, "CC_HMI_SetSpeed": 0.0},
                       "period_ms": 100}] if headunit_tx else []),
    )
    return bodycontrol, steering, headunit


class BodyControlDriver:
    """Exact replica of cc_model.BodyControl.run()'s ramp/brake profile, driving a real Node's
    TX signals instead of a shared struct. Once the ramp completes it tracks ActualSpeed off the
    real bus (read via BusMirror) rather than a direct in-memory reference to SteeringController.

    Signal overrides (set by SignalOverrideServer from the workbench) suspend the ramp/brake
    profile and transmit the injected values instead — equivalent to CANoe PutSignal()."""
    RAMP_END_TICK = 800
    RAMP_SPEED_MAX = 80.0
    BRAKE_START_TICK = 1500
    BRAKE_END_TICK = 1600

    def __init__(self, node, mirror):
        self.node, self.mirror = node, mirror
        self.tick = 0
        self._overrides: dict = {}
        self._override_lock = threading.Lock()

    def set_override(self, sig_name: str, value):
        with self._override_lock:
            self._overrides[sig_name] = value

    def clear_override(self, sig_name: str):
        with self._override_lock:
            self._overrides.pop(sig_name, None)

    def step(self):
        self.tick += 1
        with self._override_lock:
            ov = dict(self._overrides)

        if "VehicleSpeed" in ov:
            # Override active: workbench is acting as the signal source for this tick
            sim_speed = float(ov["VehicleSpeed"])
            brake = int(ov.get("BrakePedal", 0))
        else:
            brake = 1 if self.BRAKE_START_TICK <= self.tick < self.BRAKE_END_TICK else 0
            if self.tick <= self.RAMP_END_TICK:
                sim_speed = self.RAMP_SPEED_MAX * self.tick / self.RAMP_END_TICK
            else:
                sim_speed = self.mirror.get("ActualSpeed", "ActualSpeed", default=0.0)
            if brake:
                sim_speed = max(0.0, sim_speed - 5.0)

        self.node.set_signals(0, {"VehicleSpeed": sim_speed})
        self.node.set_signals(1, {"BrakePedal": brake})
        # IC_Extended: RPM/gear/telltales from workbench overrides; default to engine-off state
        self.node.set_signals(2, {
            "EngineRPM":     float(ov.get("EngineRPM", 0)),
            "GearPos":       int(ov.get("GearPos", 15)),   # 15 = auto/unset
            "TelltalesMask": int(ov.get("TelltalesMask", 0)),
        })


class SteeringControllerDriver:
    """Exact replica of cc_model.SteeringController.run()'s lag-filtered vehicle dynamics,
    reading CC_Command and BrakePedal off the real bus instead of a shared struct.

    Signal override for ActualSpeed suspends the physics model — equivalent to CANoe PutSignal()."""
    DT = 0.01
    LAG_TAU = 0.05
    MASS_EQ = 1500.0
    DRAG = 0.03
    MAX_ACC = 3.0
    MAX_DEC = -6.0

    def __init__(self, node, mirror):
        self.node, self.mirror = node, mirror
        self.speed_mps = 0.0
        self.throttle = 0.0
        self._overrides: dict = {}
        self._override_lock = threading.Lock()

    def set_override(self, sig_name: str, value):
        with self._override_lock:
            self._overrides[sig_name] = value

    def clear_override(self, sig_name: str):
        with self._override_lock:
            self._overrides.pop(sig_name, None)

    def step(self):
        with self._override_lock:
            ov = dict(self._overrides)

        if "ActualSpeed" in ov:
            # Override active: inject workbench speed, bypass physics
            kmh = float(ov["ActualSpeed"])
            self.speed_mps = kmh / 3.6
            self.node.set_signals(0, {"ActualSpeed": kmh})
            return

        cc_act = self.mirror.get("CC_Command", "CCActive", default=0)
        cc_sp = self.mirror.get("CC_Command", "CC_SetSpeed", default=0.0)
        brake = self.mirror.get("BrakePedal", "BrakePedal", default=0)

        if brake:
            target = -80.0
        elif cc_act:
            v_kmh = self.speed_mps * 3.6
            err = cc_sp - v_kmh
            target = max(min(err * 2.0, 100.0), -100.0)
        else:
            target = 0.0

        alpha = self.DT / (self.LAG_TAU + self.DT)
        self.throttle += alpha * (target - self.throttle)

        drag = self.DRAG * self.speed_mps
        force = self.throttle * 0.01 * self.MASS_EQ * self.MAX_ACC
        accel = max(min(force / self.MASS_EQ - drag, self.MAX_ACC), self.MAX_DEC)

        self.speed_mps = max(0.0, self.speed_mps + accel * self.DT)
        self.node.set_signals(0, {"ActualSpeed": self.speed_mps * 3.6})


class HeadUnitDriver:
    """Exact replica of cc_model.HeadUnit.run()'s scripted button-press sequence, published as a
    real CC_HMI frame instead of a struct write. One step = one 100ms HeadUnit tick, matching the
    original model's semantics (its `run()` was only ever called every 10 base ticks)."""

    def __init__(self, node):
        self.node = node
        self.tick = 0
        self.next_evt = 0

    def step(self):
        self.tick += 1
        if self.next_evt < len(HU_SCRIPT) and self.tick == HU_SCRIPT[self.next_evt][0]:
            _, cmd, spd = HU_SCRIPT[self.next_evt]
            self.node.set_signals(0, {"CC_HMI_Command": HU_CMD_CODE[cmd], "CC_HMI_SetSpeed": spd})
            self.next_evt += 1
        else:
            self.node.set_signals(0, {"CC_HMI_Command": HU_CMD_CODE["NOP"]})


def run(channel="vcan0", steps=2000, fast=False, csv_path=None):
    messages_by_id, resolver = load_resolver()
    registry = NodeRegistry(channel, resolver=resolver)
    mirror = BusMirror(channel, messages_by_id)
    mirror.start()

    bodycontrol, steering, headunit = build_nodes(registry)
    registry.start_all()

    bcm_driver = BodyControlDriver(bodycontrol, mirror)
    sc_driver = SteeringControllerDriver(steering, mirror)
    hu_driver = HeadUnitDriver(headunit)

    rt.register("cc-sim:bodycontrol", 10, bcm_driver.step)
    rt.register("cc-sim:steering", 10, sc_driver.step)
    rt.register("cc-sim:headunit", 100, hu_driver.step)

    log_rows = []
    dt_real = 0.0 if fast else 0.010

    try:
        for i in range(steps):
            t0 = time.monotonic()
            if csv_path:
                log_rows.append({
                    "t_ms": i * 10.0,
                    "vehicle_speed": mirror.get("VehicleSpeed", "VehicleSpeed"),
                    "brake_pedal": mirror.get("BrakePedal", "BrakePedal"),
                    "cc_active": mirror.get("CC_Command", "CCActive"),
                    "cc_set_speed": mirror.get("CC_Command", "CC_SetSpeed"),
                    "cc_state": mirror.get("CC_Command", "CC_State"),
                    "actual_speed": mirror.get("ActualSpeed", "ActualSpeed"),
                })
            if i % 100 == 0:
                print(f"  t={i*10/1000:6.2f}s  "
                      f"vspd={mirror.get('VehicleSpeed', 'VehicleSpeed'):5.1f}  "
                      f"aspd={mirror.get('ActualSpeed', 'ActualSpeed'):5.1f}  "
                      f"cc_active={int(mirror.get('CC_Command', 'CCActive'))}  "
                      f"cc_set={mirror.get('CC_Command', 'CC_SetSpeed'):3.0f}  "
                      f"brake={'Y' if mirror.get('BrakePedal', 'BrakePedal') else 'N'}")
            if not fast:
                elapsed = time.monotonic() - t0
                if elapsed < dt_real:
                    time.sleep(dt_real - elapsed)
    except KeyboardInterrupt:
        pass
    finally:
        for name in ("cc-sim:bodycontrol", "cc-sim:steering", "cc-sim:headunit"):
            rt.unregister(name)
        registry.stop_all()
        mirror.stop()

    if csv_path and log_rows:
        with open(csv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(log_rows[0].keys()))
            w.writeheader()
            w.writerows(log_rows)
        print(f"Saved: {csv_path}")

    return log_rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Real multi-node cruise-control bus simulation")
    ap.add_argument("--channel", default="vcan0")
    ap.add_argument("--steps", type=int, default=2000, help="10ms steps (default 2000 = 20s)")
    ap.add_argument("--fast", action="store_true", help="run at max speed, no real-time pacing")
    ap.add_argument("--csv", default=None, help="write a CSV log of bus-mirrored signals")
    args = ap.parse_args()
    run(channel=args.channel, steps=args.steps, fast=args.fast, csv_path=args.csv)
