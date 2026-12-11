#!/usr/bin/env python3
"""
zonal_controller_c.py — Zone C: Cabin/BCM/Seat Zonal Controller

Bridges CAN 0x510 (PowerMode) and simulated LIN cabin signals (BCM, HVAC, seat)
to SOME/IP PowerMode service (0x0107).

Usage:
    python3 zonal_controller_c.py [--dry-run] [--can-iface vcan0]
"""
from __future__ import annotations
import argparse
import socket
import struct
import threading
import time
import sys
from dataclasses import dataclass

try:
    import can
    CAN_AVAILABLE = True
except ImportError:
    CAN_AVAILABLE = False

SOMEIP_SD_MULTICAST = "239.0.0.1"
SOMEIP_SD_PORT      = 30490

SVC_POWER_MODE = 0x0107
EVT_POWER      = 0x8001

CAN_ID_POWER = 0x510


def _someip_header(service_id: int, event_id: int, payload_len: int) -> bytes:
    length = 8 + payload_len
    return struct.pack(">HHIHH BBBB",
                       service_id, event_id, length,
                       0x0000, 0x0001,
                       0x01, 0x01, 0x02, 0x00)


@dataclass
class ZoneCState:
    power_mode:    int   = 2        # 0=Off,1=Acc,2=IGN,3=Run,4=Cranking
    ignition_on:   bool  = True
    ecu_ready:     bool  = True
    wake_source:   int   = 0
    vehicle_time_s: int  = 0
    _start_time: float   = 0.0

    def __post_init__(self):
        self._start_time = time.monotonic()


def _decode_power_can(data: bytes, s: ZoneCState) -> None:
    if len(data) < 1:
        return
    s.power_mode  = data[0] & 0x0F
    s.ignition_on = (s.power_mode >= 2)
    s.ecu_ready   = bool(data[1] & 0x01) if len(data) > 1 else True


def _build_power_mode(s: ZoneCState) -> bytes:
    payload = struct.pack(">BB BB I",
        s.power_mode & 0xFF,
        (1 if s.ignition_on else 0),
        (1 if s.ecu_ready   else 0),
        s.wake_source & 0xFF,
        s.vehicle_time_s & 0xFFFFFFFF)
    return _someip_header(SVC_POWER_MODE, EVT_POWER, len(payload)) + payload


class ZonalControllerC:
    def __init__(self, can_iface: str = "vcan0", dry_run: bool = False):
        self.state   = ZoneCState()
        self.dry_run = dry_run
        self._stop   = threading.Event()
        self._lock   = threading.Lock()

        self._can_bus = None
        if not dry_run and CAN_AVAILABLE:
            try:
                self._can_bus = can.interface.Bus(can_iface, bustype="socketcan")
            except Exception as e:
                print(f"[ZoneC] CAN open failed: {e}", file=sys.stderr)

        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)

    def _send(self, pdu: bytes, label: str = "") -> None:
        if self.dry_run:
            print(f"[ZoneC SOMEIP] {label} len={len(pdu)} mode={self.state.power_mode}")
            return
        try:
            self._udp.sendto(pdu, (SOMEIP_SD_MULTICAST, SOMEIP_SD_PORT))
        except OSError as e:
            print(f"[ZoneC] UDP send: {e}", file=sys.stderr)

    def _can_rx_loop(self) -> None:
        if not self._can_bus:
            return
        while not self._stop.is_set():
            try:
                msg = self._can_bus.recv(timeout=0.1)
                if msg is None:
                    continue
                with self._lock:
                    if msg.arbitration_id == CAN_ID_POWER:
                        _decode_power_can(msg.data, self.state)
            except Exception as e:
                print(f"[ZoneC] CAN rx: {e}", file=sys.stderr)

    def run(self) -> None:
        print(f"[ZoneC] Zonal Controller C starting (dry_run={self.dry_run})")
        can_thread = threading.Thread(target=self._can_rx_loop, daemon=True)
        can_thread.start()

        t_power_last = 0.0
        CYCLE_POWER_S = 0.010  # 10 ms

        while not self._stop.is_set():
            now = time.monotonic()
            with self._lock:
                self.state.vehicle_time_s = int(now - self.state._start_time)
                if now - t_power_last >= CYCLE_POWER_S:
                    self._send(_build_power_mode(self.state), "PowerMode")
                    t_power_last = now
            time.sleep(0.002)

    def stop(self) -> None:
        self._stop.set()


def main() -> None:
    ap = argparse.ArgumentParser(description="Zone C Zonal Controller simulator")
    ap.add_argument("--can-iface", default="vcan0")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    zc = ZonalControllerC(can_iface=args.can_iface, dry_run=args.dry_run)
    try:
        zc.run()
    except KeyboardInterrupt:
        zc.stop()


if __name__ == "__main__":
    main()
