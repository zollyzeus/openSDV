#!/usr/bin/env python3
"""
run_cc_ic_manual.py — manual signal-injection demo: boots the real CruiseControl and
InstrumentCluster vECU bridges on vcan0 with NO automatic Python nodes driving the bus, so you
can inject CAN frames yourself (e.g. with `cansend`) and watch the real Instrument Cluster QEMU
window respond live. Unlike run_multi_node_e2e.py, nothing here auto-publishes VehicleSpeed,
BrakePedal or CC_HMI — the bus stays exactly as quiet as what you put on it.

Usage:
    python3 run_cc_ic_manual.py --cc-socket /tmp/cc_vecu_uart.sock --ic-socket /tmp/cc_ic_uart.sock

Then, in another terminal, inject signals with cansend (frame IDs/layout from
02_network_db/cruise_control.dbc; these byte values were computed with opensdv.core.dbc.encode()
— for a different value, call encode() the same way rather than hand-computing bytes):
    cansend vcan0 0C8#2C010000   # VehicleSpeed = 30.0 km/h
    cansend vcan0 12C#01         # BrakePedal = pressed
    cansend vcan0 1F4#0105       # CC_HMI: Command=SET(1), SetSpeed=80
    cansend vcan0 1F4#0300       # CC_HMI: Command=CANCEL(3)
"""
from __future__ import annotations
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, HERE)

from opensdv.core import can_io  # noqa: E402
from multi_node_simulation import BusMirror, load_resolver  # noqa: E402
from run_multi_node_e2e import build_cc_bridge, build_ic_bridge  # noqa: E402


def run(channel="vcan0", cc_socket="/tmp/cc_vecu_uart.sock", ic_socket="/tmp/cc_ic_uart.sock",
        publish_every_s=0.1):
    messages_by_id, resolver = load_resolver()
    mirror = BusMirror(channel, messages_by_id)
    mirror.start()

    cc_bridge = build_cc_bridge(cc_socket, resolver, mirror)
    print(f"Connecting to CruiseControl vECU UART at {cc_socket} ...")
    cc_bridge.connect()
    bus_tx_sock = can_io.open_socket(channel, recv_own=False, timeout=0.2)
    cc_bridge.pump_vecu_output(bus_tx_sock)

    ic_bridge = build_ic_bridge(ic_socket, resolver, mirror)
    print(f"Connecting to InstrumentCluster vECU UART at {ic_socket} ...")
    ic_bridge.connect()

    print("\nBoth vECUs connected. Nothing is auto-publishing signals — inject CAN frames\n"
          "yourself, e.g.:\n"
          "  cansend vcan0 0C8#2C010000   # VehicleSpeed = 30.0 km/h\n"
          "  cansend vcan0 12C#01         # BrakePedal = pressed\n"
          "  cansend vcan0 1F4#0105       # CC_HMI: SET, 80 km/h\n"
          "  cansend vcan0 1F4#0300       # CC_HMI: CANCEL\n"
          "Watch the Instrument Cluster QEMU window update live. Ctrl-C to stop.\n")

    try:
        while True:
            cc_bridge.publish()
            ic_bridge.publish()
            if int(time.time()) % 2 == 0:
                print(f"  v={mirror.get('VehicleSpeed','VehicleSpeed'):5.1f} "
                      f"brake={int(mirror.get('BrakePedal','BrakePedal'))} "
                      f"hmi={int(mirror.get('CC_HMI','CC_HMI_Command'))} "
                      f"-> cc_active={int(mirror.get('CC_Command','CCActive'))} "
                      f"cc_state={int(mirror.get('CC_Command','CC_State'))} "
                      f"cc_set={mirror.get('CC_Command','CC_SetSpeed'):3.0f}",
                      end="\r")
            time.sleep(publish_every_s)
    except KeyboardInterrupt:
        pass
    finally:
        print("\nStopping...")
        cc_bridge.close()
        bus_tx_sock.close()
        ic_bridge.close()
        mirror.stop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Manual CAN signal injection demo for the real vECUs")
    ap.add_argument("--channel", default="vcan0")
    ap.add_argument("--cc-socket", default="/tmp/cc_vecu_uart.sock")
    ap.add_argument("--ic-socket", default="/tmp/cc_ic_uart.sock")
    args = ap.parse_args()
    run(channel=args.channel, cc_socket=args.cc_socket, ic_socket=args.ic_socket)
