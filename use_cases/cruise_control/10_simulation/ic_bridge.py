#!/usr/bin/env python3
"""
ic_bridge.py — rest-of-bus simulation -> QEMU Instrument Cluster ECU bridge.

Runs the BCM / CruiseControl / SteeringController / HeadUnit reference model
(05_model/cc_model.py) and streams CAN signal updates as text lines over a
Unix-domain socket that QEMU exposes as the IC ECU's PL011 UART0
(-serial chardev:uart0,...). The IC binary running inside QEMU parses each
line and redraws the instrument cluster on its PL110 framebuffer, which
QEMU's SDL window displays as the virtual instrument cluster — this script
is the "CANoe" side of the CANoe / vVirtualTarget pair.

Usage:
    python3 ic_bridge.py [--socket PATH] [--steps N] [--fast]
"""
from __future__ import annotations
import sys
import os
import socket
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "05_model"))
from cc_model import (
    CanBus, CruiseControl, SteeringController, BodyControl, HeadUnit,
    CcHmiCmd,
)

HU_LABELS = {
    CcHmiCmd.NOP:    "IDLE",
    CcHmiCmd.SET:    "SET",
    CcHmiCmd.RESUME: "RESUME",
    CcHmiCmd.CANCEL: "CANCEL",
    CcHmiCmd.ACCEL:  "ACCEL",
    CcHmiCmd.DECEL:  "DECEL",
}


def connect(sock_path: str, timeout_s: float = 30.0) -> socket.socket:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            sock.connect(sock_path)
            return sock
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"Could not connect to {sock_path} — is QEMU running "
                    f"with -chardev socket,id=uart0,path={sock_path},server=on,wait=off ?"
                )
            print(f"  waiting for QEMU UART socket at {sock_path} ...")
            time.sleep(0.5)


def main() -> None:
    ap = argparse.ArgumentParser(description="CAN bus -> QEMU IC ECU bridge")
    ap.add_argument("--socket", default="/tmp/cc_ic_uart.sock")
    ap.add_argument("--steps", type=int, default=2000, help="10ms steps (default 2000 = 20s)")
    ap.add_argument("--fast", action="store_true", help="run at max speed, no real-time pacing")
    ap.add_argument("--send-every", type=int, default=10,
                     help="send a UART update every N 10ms ticks (default 10 = 100ms)")
    ap.add_argument("--hu-udp", type=int, default=0, metavar="PORT",
                     help="also receive the Android head unit's SOME/IP climate events on this UDP "
                          "port (30504 = same port as HIL) and forward them to the cluster")
    args = ap.parse_args()

    print(f"Connecting to QEMU IC ECU UART at {args.socket} ...")
    sock = connect(args.socket)
    print("Connected. Starting bus simulation.")

    bus = CanBus()
    cc  = CruiseControl(bus)
    sc  = SteeringController(bus)
    bcm = BodyControl(bus)
    hu  = HeadUnit(bus)

    hu_climate = None
    if args.hu_udp:
        from hu_someip import HuClimate
        hu_climate = HuClimate(port=args.hu_udp)
        print(f"Listening for head-unit climate events on UDP :{args.hu_udp}")

    dt_real = 0.0 if args.fast else 0.010
    last_hu_cmd = CcHmiCmd.NOP

    try:
        for i in range(args.steps):
            t0 = time.monotonic()

            bcm.run()
            sc.run()
            cc.run()
            if i % 10 == 0:
                hu.run()
                if bus.hmi_command != CcHmiCmd.NOP:
                    last_hu_cmd = bus.hmi_command

            if i % args.send_every == 0:
                hu_label = HU_LABELS.get(last_hu_cmd, "IDLE")
                line = (
                    f"V:{bus.vehicle_speed:.2f} "
                    f"A:{bus.actual_speed:.2f} "
                    f"S:{int(bus.cc_state)} "
                    f"B:{1 if bus.brake_pedal else 0} "
                    f"P:{cc.pid_output:.2f} "
                    f"T:{bus.cc_set_speed:.0f} "
                    f"H:{hu_label}"
                )
                if hu_climate is not None:
                    hu_climate.poll()
                    if hu_climate.received:
                        line += hu_climate.uart_fields()
                line += "\n"
                try:
                    sock.sendall(line.encode())
                except BrokenPipeError:
                    print("QEMU UART disconnected — stopping.")
                    break

                if i % 50 == 0:
                    print(f"  t={i*10/1000:6.2f}s  v={bus.vehicle_speed:5.1f} "
                          f"a={bus.actual_speed:5.1f}  state={bus.cc_state.name:<9} "
                          f"set={bus.cc_set_speed:3.0f}  brake={'Y' if bus.brake_pedal else 'N'}")

            if not args.fast:
                elapsed = time.monotonic() - t0
                if elapsed < dt_real:
                    time.sleep(dt_real - elapsed)
    except KeyboardInterrupt:
        pass
    finally:
        if hu_climate is not None:
            hu_climate.close()
        sock.close()
        print("Bridge stopped.")


if __name__ == "__main__":
    main()
