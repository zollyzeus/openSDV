#!/usr/bin/env python3
"""
run_multi_node_e2e.py — Phase 2 item 4: verify signals actually flow
    bus -> CruiseControl vECU -> bus -> SteeringController/InstrumentCluster vECUs.

Wires together the real multi-node architecture built across Phase 2:
  - BodyControl, SteeringController, HeadUnit: real opensdv.core.nodes.Node instances on a real
    SocketCAN channel (multi_node_simulation.py).
  - CruiseControl: the real embedded binary (09_vecu/cc_vecu/cc_vecu.elf) running headless in
    QEMU, bridged onto the same bus via opensdv.targets.vecu_can_bridge.VecuUartBridge — it reads
    VehicleSpeed/BrakePedal/CC_HMI/ActualSpeed off the real bus and its own CruiseControl_Run()
    output is re-encoded as real CC_Command + IC_Display frames back onto the bus.
  - InstrumentCluster: the real embedded binary (09_vecu/ic_display/ic_display.elf), bridged the
    same way (receive-only: it has no CAN output, just a framebuffer QEMU renders).

This is the project's own acceptance-test shape (prompt.md's "ready for testing" scenario) run
one level down from the full ARXML/AUTOSAR pipeline: a HeadUnit SET command must visibly produce
a CruiseControl state change AND a SteeringController speed response, with both the vECU and the
Python-modeled nodes seeing it over the same real bus — not asserted in-process.

Usage:
    python3 run_multi_node_e2e.py [--channel vcan0] [--steps 1200]
        [--cc-socket /tmp/cc_vecu_uart.sock] [--ic-socket /tmp/cc_ic_uart.sock]
        [--no-ic]   # skip the Instrument Cluster vECU (CruiseControl-only check)
"""
from __future__ import annotations
import argparse
import json
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(__file__))
from multi_node_simulation import (  # noqa: E402
    BodyControlDriver, BusMirror, HeadUnitDriver, SteeringControllerDriver,
    build_nodes, load_resolver,
)

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, REPO_ROOT)
from opensdv.core import can_io  # noqa: E402
from opensdv.core.nodes import NodeRegistry  # noqa: E402
from opensdv.core.rtsched import rt  # noqa: E402
from opensdv.targets.vecu_can_bridge import VecuUartBridge  # noqa: E402


OVERRIDE_SOCK = "/tmp/cc_signal_override.sock"


class SignalOverrideServer:
    """Unix-socket server that accepts JSON signal override lines from the workbench/test panel.

    This is the openSDV equivalent of CANoe's PutSignal() / panel signal injection:
    values are written INTO the source simulation node's override dict; that node transmits
    them in its next periodic cycle.  There is exactly ONE CAN sender per message ID — the
    simulation driver — not a competing transmitter from the test panel.

    Protocol: each connected client sends newline-delimited JSON objects, e.g.
        {"V": 100.0, "B": 0, "N": 2200, "G": 1}

    Supported keys and their target simulation driver signal:
        V  → BodyControlDriver   VehicleSpeed  (km/h)
        B  → BodyControlDriver   BrakePedal    (0/1)
        A  → SteeringController  ActualSpeed   (km/h)
        N  → BodyControlDriver   EngineRPM     (rpm, IC_Extended msg)
        G  → BodyControlDriver   GearPos       (0-14; 15=auto)
        K  → BodyControlDriver   TelltalesMask (11-bit bitmask)
    """

    _SIG_MAP = {
        "V": ("bcm", "VehicleSpeed"),
        "B": ("bcm", "BrakePedal"),
        "A": ("sc",  "ActualSpeed"),
        "N": ("bcm", "EngineRPM"),
        "G": ("bcm", "GearPos"),
        "K": ("bcm", "TelltalesMask"),
    }

    def __init__(self, bcm_driver, sc_driver):
        self._bcm = bcm_driver
        self._sc  = sc_driver
        self._sock = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        try:
            os.unlink(OVERRIDE_SOCK)
        except FileNotFoundError:
            pass
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(OVERRIDE_SOCK)
        self._sock.listen(8)
        self._sock.settimeout(0.5)
        self._thread = threading.Thread(target=self._run, daemon=True, name="override-server")
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True,
                             name="override-client").start()

    def _handle(self, conn):
        buf = ""
        try:
            conn.settimeout(5.0)
            while not self._stop.is_set():
                try:
                    chunk = conn.recv(4096).decode(errors="replace")
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buf += chunk
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    self._apply(line.strip())
        except OSError:
            pass
        finally:
            try: conn.close()
            except OSError: pass

    def _apply(self, line: str):
        if not line:
            return
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return
        for key, val in data.items():
            mapping = self._SIG_MAP.get(key)
            if mapping is None:
                continue
            driver_id, sig_name = mapping
            driver = self._bcm if driver_id == "bcm" else self._sc
            driver.set_override(sig_name, val)

    def stop(self):
        self._stop.set()
        if self._sock:
            try: self._sock.close()
            except OSError: pass
        if self._thread:
            self._thread.join(timeout=1.0)
        try:
            os.unlink(OVERRIDE_SOCK)
        except FileNotFoundError:
            pass


def build_cc_bridge(socket_path, resolver, mirror):
    """VehicleSpeed/BrakePedal/CC_HMI/ActualSpeed off the real bus -> the CC vECU's UART;
    the CC vECU's own ACT/SET/ST/WARN + ICST/ICSET/ICACT/ICWARN output -> real CC_Command +
    IC_Display CAN frames."""
    return VecuUartBridge(
        socket_path, resolver,
        tx_fields=[
            ("V", "VehicleSpeed", "VehicleSpeed"),
            ("B", "BrakePedal", "BrakePedal"),
            ("H", "CC_HMI", "CC_HMI_Command"),
            ("T", "CC_HMI", "CC_HMI_SetSpeed"),
            ("A", "ActualSpeed", "ActualSpeed"),
        ],
        rx_fields=[
            ("ACT", "CC_Command", "CCActive"), ("SET", "CC_Command", "CC_SetSpeed"),
            ("ST", "CC_Command", "CC_State"), ("WARN", "CC_Command", "CC_WarningLevel"),
            ("ICST", "IC_Display", "IC_CC_State"), ("ICSET", "IC_Display", "IC_SetSpeed"),
            ("ICACT", "IC_Display", "IC_ActualSpeed"), ("ICWARN", "IC_Display", "IC_Warning"),
        ],
        value_source=mirror.get,
    )


def build_ic_bridge(socket_path, resolver, mirror):
    """Full IC signal set from vcan0 -> Instrument Cluster vECU UART.

    CAN sources:
      - VehicleSpeed(200), ActualSpeed(201), BrakePedal(300), CC_Command(100), CC_HMI(500)
        — existing cruise-control messages
      - IC_HMI_Status(560): DoorOpen/FuelLow/LeftTurn/RightTurn/HighBeam/MusicOn/EcoOn/NavMode
      - IC_Extended(561): EngineRPM/GearPos/TelltalesMask

    Special UART encoding:
      K  — telltales bitmask sent as lowercase hex (matches IC vECU strtol parse)
      G  — GearPos=15 means auto (-1 in UART); others pass through as integer
      Z  — NavMode=15 means auto (-1 in UART); others pass through as integer
      H  — numeric CC_HMI_Command value (0-5) sent as integer string

    P (pid_output) is not on the real bus; IC binary defaults missing fields to 0."""
    def _value(msg_name, sig_name, default=0.0):
        val = mirror.get(msg_name, sig_name, default)
        if msg_name == "IC_Extended" and sig_name == "GearPos" and val >= 15:
            return -1
        if msg_name == "IC_HMI_Status" and sig_name == "NavMode" and val >= 15:
            return -1
        return val

    return VecuUartBridge(
        socket_path, resolver,
        tx_fields=[
            ("V", "VehicleSpeed",   "VehicleSpeed"),
            ("A", "ActualSpeed",    "ActualSpeed"),
            ("S", "CC_Command",     "CC_State"),
            ("B", "BrakePedal",     "BrakePedal"),
            ("T", "CC_Command",     "CC_SetSpeed"),
            ("H", "CC_HMI",         "CC_HMI_Command"),
            ("N", "IC_Extended",    "EngineRPM"),
            ("G", "IC_Extended",    "GearPos"),
            ("K", "IC_Extended",    "TelltalesMask"),
            ("D", "IC_HMI_Status",  "DoorOpen"),
            ("F", "IC_HMI_Status",  "FuelLow"),
            ("L", "IC_HMI_Status",  "LeftTurn"),
            ("R", "IC_HMI_Status",  "RightTurn"),
            ("X", "IC_HMI_Status",  "HighBeam"),
            ("M", "IC_HMI_Status",  "MusicOn"),
            ("E", "IC_HMI_Status",  "EcoOn"),
            ("Z", "IC_HMI_Status",  "NavMode"),
            # HVAC (CAN 590, emitted by the shared hub). Present-only keys in tasks.c.
            ("x", "HVACStatus",     "HvacSetpoint_C"),
            ("z", "HVACStatus",     "HvacFanSpeed"),
            ("y", "HVACStatus",     "HvacAcOn"),
            # TelltaleMask2 / NavExtended / EVStatus (panel-driven, CAN 562/570/580)
            ("m", "TelltaleMask2",  "ABSFault"),
            ("C", "NavExtended",    "SpeedLimit"),
            ("I", "NavExtended",    "ETASeconds"),
            ("d", "NavExtended",    "NavDistance_m"),
            ("e", "EVStatus",       "ERange_km"),
            ("r", "EVStatus",       "RegenPower_kW"),
        ],
        value_source=_value,
        formatters={
            "K": lambda v: f"{int(v):x}",
            "G": lambda v: str(int(v)),
            "Z": lambda v: str(int(v)),
            "H": lambda v: str(int(v)),
            "N": lambda v: f"{int(v)}",
            "x": lambda v: str(int(v)),
            "z": lambda v: str(int(v)),
            # y: bit0 = EVReady (EVStatus), bit1 = AC on (HVACStatus)
            "y": lambda v: str((int(v) << 1) | int(mirror.get("EVStatus", "EVReady", 0))),
            # m: the six TelltaleMask2 bits packed ABS|ESC|TPMS|HSA|RearFog|FrontFog
            "m": lambda v: str(sum(int(mirror.get("TelltaleMask2", n, 0)) << i for i, n in enumerate(
                ("ABSFault", "ESCActive", "TPMSFault", "HSAActive", "RearFog", "FrontFog")))),
            "C": lambda v: str(int(v)), "I": lambda v: str(int(v)), "d": lambda v: str(int(v)),
            "e": lambda v: str(int(v)), "r": lambda v: str(int(v)),
        },
    )


def run(channel="vcan0", steps=1200, cc_socket="/tmp/cc_vecu_uart.sock",
        ic_socket="/tmp/cc_ic_uart.sock", use_ic=True, use_cc=True, use_headunit=True,
        publish_every_s=0.1):
    messages_by_id, resolver = load_resolver()
    registry = NodeRegistry(channel, resolver=resolver)
    mirror = BusMirror(channel, messages_by_id)
    mirror.start()

    bodycontrol, steering, headunit = build_nodes(registry, headunit_tx=use_headunit)
    registry.start_all()
    bcm_driver = BodyControlDriver(bodycontrol, mirror)
    sc_driver = SteeringControllerDriver(steering, mirror)
    rt.register("e2e:bodycontrol", 10, bcm_driver.step)
    rt.register("e2e:steering", 10, sc_driver.step)
    if use_headunit:
        hu_driver = HeadUnitDriver(headunit)
        rt.register("e2e:headunit", 100, hu_driver.step)

    override_server = SignalOverrideServer(bcm_driver, sc_driver)
    override_server.start()
    print(f"Signal override server listening on {OVERRIDE_SOCK}")

    cc_bridge = None
    bus_tx_sock = None
    if use_cc:
        cc_bridge = build_cc_bridge(cc_socket, resolver, mirror)
        print(f"Connecting to CruiseControl vECU UART at {cc_socket} ...")
        cc_bridge.connect()
        bus_tx_sock = can_io.open_socket(channel, recv_own=False, timeout=0.2)
        cc_bridge.pump_vecu_output(bus_tx_sock)
    else:
        print("CC vECU UART bridge disabled (--no-cc): CC vECU runs on direct CAN")

    ic_bridge = None
    if use_ic:
        ic_bridge = build_ic_bridge(ic_socket, resolver, mirror)
        print(f"Connecting to InstrumentCluster vECU UART at {ic_socket} ...")
        ic_bridge.connect()

    stop_evt = threading.Event()

    def _publisher():
        while not stop_evt.is_set():
            if cc_bridge is not None:
                cc_bridge.publish()
            if ic_bridge is not None:
                ic_bridge.publish()
            time.sleep(publish_every_s)

    pub_thread = threading.Thread(target=_publisher, daemon=True, name="e2e-publisher")
    pub_thread.start()

    try:
        for i in range(steps):
            if i % 100 == 0:
                print(f"  t={i*10/1000:6.2f}s  "
                      f"vspd={mirror.get('VehicleSpeed', 'VehicleSpeed'):5.1f}  "
                      f"aspd={mirror.get('ActualSpeed', 'ActualSpeed'):5.1f}  "
                      f"cc_active={int(mirror.get('CC_Command', 'CCActive'))}  "
                      f"cc_state={int(mirror.get('CC_Command', 'CC_State'))}  "
                      f"cc_set={mirror.get('CC_Command', 'CC_SetSpeed'):3.0f}")
            time.sleep(0.01)
    except KeyboardInterrupt:
        pass
    finally:
        stop_evt.set()
        pub_thread.join(timeout=2.0)
        override_server.stop()
        for name in ("e2e:bodycontrol", "e2e:steering"):
            rt.unregister(name)
        if use_headunit:
            rt.unregister("e2e:headunit")
        registry.stop_all()
        mirror.stop()
        if cc_bridge is not None:
            cc_bridge.close()
        if bus_tx_sock is not None:
            bus_tx_sock.close()
        if ic_bridge is not None:
            ic_bridge.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="End-to-end multi-node + vECU signal-flow check")
    ap.add_argument("--profile", default="sil", help="network_config.json profile (default sil)")
    ap.add_argument("--channel", default=None, help="CAN channel (default: the profile's bus)")
    ap.add_argument("--steps", type=int, default=1200, help="10ms steps (default 1200 = 12s)")
    ap.add_argument("--cc-socket", default="/tmp/cc_vecu_uart.sock")
    ap.add_argument("--ic-socket", default="/tmp/cc_ic_uart.sock")
    ap.add_argument("--no-ic", action="store_true", help="skip the Instrument Cluster vECU")
    ap.add_argument("--no-cc", action="store_true",
                    help="skip CC vECU UART bridge (CC vECU uses direct CAN, Phase B-CC)")
    ap.add_argument("--no-headunit", action="store_true",
                    help="disable HeadUnit simulation (tests control VehicleSpeed directly)")
    args = ap.parse_args()
    from opensdv.core import netconfig
    cfg = netconfig.load(args.profile)
    sim_nodes = cfg.simulated_by("e2e_sim")
    if not sim_nodes:
        raise SystemExit(f"profile '{args.profile}' has no e2e_sim nodes; nothing for this simulation to drive")
    if args.channel is None:
        args.channel = cfg.bus
    netconfig.claim_bus(args.channel, args.profile, "e2e_sim")   # refuses to double-write another profile's bus
    print(cfg.table(), flush=True)
    run(channel=args.channel, steps=args.steps, cc_socket=args.cc_socket,
        ic_socket=args.ic_socket, use_ic=not args.no_ic, use_cc=not args.no_cc,
        use_headunit=not args.no_headunit)
