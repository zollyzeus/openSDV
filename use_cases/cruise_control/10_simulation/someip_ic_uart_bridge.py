#!/usr/bin/env python3
"""
someip_ic_uart_bridge.py — QNX ECU SOME/IP → IC UART bridge.

Receives SOME/IP event notifications from the QNX SDP 8.0 CruiseControl ECU
(UDP :30500) and feeds them into the openSDV SIL IC display (QEMU arm virt)
via the same UART protocol run_feature_loop.py uses, closing the
"QNX ECU drives the IC cluster" loop for the hackathon demo.

SOME/IP packet layout (22 bytes, from qnx_cruise_ecu.c someip_thread):
  bytes  0- 1: service_id
  bytes  2- 3: method_id
  bytes  4- 7: length (= 14 = 8 header tail + 6 payload)
  bytes  8- 9: client_id
  bytes 10-11: session counter (monotonic)
  byte  12:    protocol version (0x01)
  byte  13:    interface version (0x01)
  byte  14:    message type (0x02 = notification)
  byte  15:    return code (0x00 = OK)
  bytes 16-17: vehicle_speed_kph  uint16 big-endian
  byte  18:    cc_flags = (cc_enabled << 1) | cc_active
  bytes 19-20: cc_target_kph  uint16 big-endian
  byte  21:    padding

IC UART protocol (ic_display/uart.c + tasks.c):
  KEY:VALUE pairs space-separated on ONE line ending \\n
  Keys used here: V=speed  S=cc_state  T=set_speed  N=rpm  G=gear
  All other IC signals keep their defaults (EV, HVAC, nav, etc.)

Usage:
  python3 someip_ic_uart_bridge.py \\
      [--someip-port 30500]  [--someip-host localhost] \\
      [--uart /tmp/cc_ic_uart_sil.sock] \\
      [--verbose]
"""
from __future__ import annotations

import argparse
import socket as _socket
import struct
import sys
import time

SOMEIP_MIN_LEN = 22  # 16-byte header + 6-byte payload

# Full UART state — only V/S/T/N/G are live from SOME/IP;
# everything else stays at these defaults so the IC cluster
# shows all widgets correctly.
_state: dict = {
    "V": 0,    # vehicle speed km/h  ← SOME/IP live
    "A": 0,    # actual speed (mirrors V for SIL)
    "S": 0,    # cc_state 0=inactive 1=active  ← SOME/IP live
    "B": 0,    # brake
    "P": 0.0,  # pid_out
    "T": 0,    # cc set-speed km/h  ← SOME/IP live
    "H": "IDLE",
    "D": 0,    # door_open
    "F": 0,    # fuel_low
    "L": 0,    # left_turn
    "R": 0,    # right_turn
    "X": 0,    # high_beam
    "N": 800,  # RPM  ← derived from speed
    "G": 0,    # gear 0=P 1=D  ← derived from speed
    "K": "0",
    "Z": 0,    # nav_mode
    "M": 1,    # music_on
    "E": 1,    # eco_on
    "Q": 0,
    "e": 212,  # ev_range_km
    "y": 1,    # ev_ready
    "J": 24,   # ambient_temp_c
    "x": 22,   # hvac_setpoint_c
    "z": 2,    # hvac_fan_speed
}


def _rpm_from_speed(speed_kph: int) -> int:
    """Linear RPM model matching the IC's visual expectation."""
    if speed_kph == 0:
        return 800
    return min(6000, 800 + speed_kph * 22)


def _uart_line(state: dict) -> bytes:
    parts = []
    for k in sorted(state.keys()):
        v = state[k]
        parts.append(f"{k}:{v:.2f}" if isinstance(v, float) else f"{k}:{v}")
    return (" ".join(parts) + "\n").encode()


def _parse_someip(data: bytes) -> dict | None:
    """Return parsed fields or None if packet is malformed."""
    if len(data) < SOMEIP_MIN_LEN:
        return None
    speed  = struct.unpack(">H", data[16:18])[0]
    flags  = data[18]
    target = struct.unpack(">H", data[19:21])[0]
    session = struct.unpack(">H", data[10:12])[0]
    return {"speed": speed, "cc_active": flags & 0x1,
            "cc_enabled": (flags >> 1) & 0x1,
            "target": target, "session": session}


def _uart_connect(path: str, timeout_s: float = 10.0) -> _socket.socket | None:
    s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            s.connect(path)
            return s
        except (FileNotFoundError, ConnectionRefusedError):
            time.sleep(0.3)
    s.close()
    return None


def run(someip_host: str, someip_port: int, uart_path: str, verbose: bool) -> None:
    # UDP socket for SOME/IP receive
    udp = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    udp.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
    udp.settimeout(0.5)
    try:
        udp.bind((someip_host, someip_port))
    except OSError as e:
        print(f"[bridge] Cannot bind UDP {someip_host}:{someip_port}: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"[bridge] Listening for SOME/IP on UDP :{someip_port}")

    # Unix socket to IC display
    if uart_path:
        print(f"[bridge] Connecting to IC UART at {uart_path} ...")
        uart = _uart_connect(uart_path)
        if uart is None:
            print(f"[bridge] WARN: could not connect to {uart_path} — "
                  "UART output disabled (IC SIL not running?)", file=sys.stderr)
        else:
            print(f"[bridge] Connected to IC UART")
    else:
        uart = None

    pkt_count = 0
    try:
        while True:
            try:
                data, addr = udp.recvfrom(256)
            except _socket.timeout:
                continue

            parsed = _parse_someip(data)
            if parsed is None:
                continue

            speed = min(parsed["speed"], 250)
            _state["V"] = speed
            _state["A"] = speed
            _state["S"] = 1 if parsed["cc_active"] else 0
            _state["T"] = min(parsed["target"], 250)
            _state["N"] = _rpm_from_speed(speed)
            _state["G"] = 0 if speed == 0 else 1
            pkt_count += 1

            line = _uart_line(_state)
            if uart:
                try:
                    uart.sendall(line)
                except (BrokenPipeError, OSError):
                    print("[bridge] UART socket closed — reconnecting ...", file=sys.stderr)
                    uart.close()
                    uart = _uart_connect(uart_path, timeout_s=5.0)

            if verbose or pkt_count % 10 == 1:
                print(f"\r[bridge] #{pkt_count:5d}  "
                      f"speed={speed:3d} km/h  "
                      f"cc_active={parsed['cc_active']}  "
                      f"target={parsed['target']:3d} km/h  "
                      f"sess={parsed['session']:5d}", end="", flush=True)

    except KeyboardInterrupt:
        print("\n[bridge] stopped")
    finally:
        udp.close()
        if uart:
            uart.close()


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Forward QNX ECU SOME/IP signals to the openSDV SIL IC UART")
    ap.add_argument("--someip-host", default="0.0.0.0",
                    help="Host/address to bind for SOME/IP UDP (default: 0.0.0.0)")
    ap.add_argument("--someip-port", type=int, default=30500,
                    help="SOME/IP UDP port (default: 30500)")
    ap.add_argument("--uart", default="/tmp/cc_ic_uart_sil.sock", metavar="PATH",
                    help="IC display UART Unix socket path (default: /tmp/cc_ic_uart_sil.sock)")
    ap.add_argument("--no-uart", action="store_true",
                    help="Print SOME/IP data only, do not forward to IC UART")
    ap.add_argument("--verbose", action="store_true",
                    help="Print every packet (default: every 10th)")
    args = ap.parse_args()

    uart_path = None if args.no_uart else args.uart
    run(args.someip_host, args.someip_port, uart_path, args.verbose)


if __name__ == "__main__":
    main()
