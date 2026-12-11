#!/usr/bin/env python3
"""
zonal_controller_b.py — Zone B: Rear/Body/TPMS Zonal Controller

Bridges CAN/LIN legacy ECUs (BodyECU, TPMS_ECU, BCM) to SOME/IP backbone.

Signal flow:
  CAN vcan0 (0x2A0 body, 0x380 TPMS)
  LIN vlin0 (door sensors, seat sensors, lighting → LIN schedule sim)
      └─► SOME/IP multicast
            Services: BodyStatus (0x0104)
                       TPMS_Status (0x0105)

Usage:
    python3 zonal_controller_b.py [--dry-run] [--can-iface vcan0]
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

SVC_BODY_STATUS  = 0x0104
SVC_TPMS_STATUS  = 0x0105
EVT_BODY         = 0x8001
EVT_BODY_SEAT    = 0x8002
EVT_TPMS         = 0x8001

CAN_ID_BODY  = 0x2A0
CAN_ID_TPMS  = 0x380


def _someip_header(service_id: int, event_id: int, payload_len: int) -> bytes:
    length = 8 + payload_len
    return struct.pack(">HHIHH BBBB",
                       service_id, event_id, length,
                       0x0000, 0x0001,
                       0x01, 0x01, 0x02, 0x00)


@dataclass
class ZoneBState:
    # Body status (CAN 0x2A0)
    fuel_pct:          float = 75.0
    dist_to_empty_km:  float = 350.0
    batt_mv:           int   = 14200
    ambient_temp_c:    int   = 25

    # LIN-sourced body signals (simulated LIN schedule)
    door_fl: bool = False
    door_fr: bool = False
    door_rl: bool = False
    door_rr: bool = False
    hood_open:   bool = False
    trunk_open:  bool = False
    childlock_rl: bool = False
    childlock_rr: bool = False
    window_fl_pct: int = 100
    window_fr_pct: int = 100

    turn_left:  bool = False
    turn_right: bool = False
    hazard:     bool = False
    high_beam:  bool = False
    low_beam:   bool = False
    fog_front:  bool = False
    fog_rear:   bool = False
    dimming:    int = 80

    seatbelt_driver:    bool = False
    seatbelt_passenger: bool = False
    seat_occ_d:  bool = True
    seat_occ_p:  bool = False
    seat_occ_rl: bool = False
    seat_occ_rr: bool = False

    # TPMS (CAN 0x380)
    tire_fl_kpa: int = 220
    tire_fr_kpa: int = 220
    tire_rl_kpa: int = 220
    tire_rr_kpa: int = 220
    tpms_warning: int = 0


def _decode_body_can(data: bytes, s: ZoneBState) -> None:
    if len(data) < 6:
        return
    s.fuel_pct = data[0] * 0.4
    dte_raw = struct.unpack_from(">H", data, 2)[0]
    s.dist_to_empty_km = dte_raw * 0.1
    batt_raw = struct.unpack_from(">H", data, 4)[0]
    s.batt_mv = batt_raw
    if len(data) >= 7:
        s.ambient_temp_c = data[6] - 40


def _decode_tpms_can(data: bytes, s: ZoneBState) -> None:
    if len(data) < 4:
        return
    s.tire_fl_kpa = data[0] * 4
    s.tire_fr_kpa = data[1] * 4
    s.tire_rl_kpa = data[2] * 4
    s.tire_rr_kpa = data[3] * 4
    # warning: any < 200 kPa
    low = any(p < 200 for p in [s.tire_fl_kpa, s.tire_fr_kpa,
                                  s.tire_rl_kpa, s.tire_rr_kpa])
    flat = any(p < 100 for p in [s.tire_fl_kpa, s.tire_fr_kpa,
                                   s.tire_rl_kpa, s.tire_rr_kpa])
    s.tpms_warning = 2 if flat else (1 if low else 0)


def _build_body_status(s: ZoneBState) -> bytes:
    door_flags = (
        (1 if s.door_fl else 0) |
        (1 if s.door_fr else 0) << 1 |
        (1 if s.door_rl else 0) << 2 |
        (1 if s.door_rr else 0) << 3 |
        (1 if s.hood_open  else 0) << 4 |
        (1 if s.trunk_open else 0) << 5 |
        (1 if s.childlock_rl else 0) << 6 |
        (1 if s.childlock_rr else 0) << 7
    )
    light_flags = (
        (1 if s.turn_left  else 0) |
        (1 if s.turn_right else 0) << 1 |
        (1 if s.hazard     else 0) << 2 |
        (1 if s.high_beam  else 0) << 3 |
        (1 if s.low_beam   else 0) << 4 |
        (1 if s.fog_front  else 0) << 5 |
        (1 if s.fog_rear   else 0) << 6
    )
    payload = struct.pack(">BB BB BB b B",
        door_flags, light_flags,
        s.window_fl_pct & 0xFF,
        s.window_fr_pct & 0xFF,
        s.dimming & 0xFF, 0,
        s.ambient_temp_c & 0x7F,
        0
    )
    return _someip_header(SVC_BODY_STATUS, EVT_BODY, len(payload)) + payload


def _build_seatbelt_status(s: ZoneBState) -> bytes:
    flags = (
        (1 if s.seatbelt_driver    else 0) |
        (1 if s.seatbelt_passenger else 0) << 1 |
        (1 if s.seat_occ_d  else 0) << 2 |
        (1 if s.seat_occ_p  else 0) << 3 |
        (1 if s.seat_occ_rl else 0) << 4 |
        (1 if s.seat_occ_rr else 0) << 5
    )
    payload = struct.pack(">B", flags)
    return _someip_header(SVC_BODY_STATUS, EVT_BODY_SEAT, len(payload)) + payload


def _build_tpms_status(s: ZoneBState) -> bytes:
    payload = struct.pack(">HHHH B",
        s.tire_fl_kpa, s.tire_fr_kpa,
        s.tire_rl_kpa, s.tire_rr_kpa,
        s.tpms_warning & 0xFF)
    return _someip_header(SVC_TPMS_STATUS, EVT_TPMS, len(payload)) + payload


class ZonalControllerB:
    def __init__(self, can_iface: str = "vcan0", dry_run: bool = False):
        self.state   = ZoneBState()
        self.dry_run = dry_run
        self._stop   = threading.Event()
        self._lock   = threading.Lock()

        self._can_bus = None
        if not dry_run and CAN_AVAILABLE:
            try:
                self._can_bus = can.interface.Bus(can_iface, bustype="socketcan")
            except Exception as e:
                print(f"[ZoneB] CAN open failed: {e}", file=sys.stderr)

        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)

    def _send(self, pdu: bytes, label: str = "") -> None:
        if self.dry_run:
            print(f"[ZoneB SOMEIP] {label} len={len(pdu)}")
            return
        try:
            self._udp.sendto(pdu, (SOMEIP_SD_MULTICAST, SOMEIP_SD_PORT))
        except OSError as e:
            print(f"[ZoneB] UDP send: {e}", file=sys.stderr)

    def _can_rx_loop(self) -> None:
        if not self._can_bus:
            return
        while not self._stop.is_set():
            try:
                msg = self._can_bus.recv(timeout=0.1)
                if msg is None:
                    continue
                with self._lock:
                    if   msg.arbitration_id == CAN_ID_BODY:
                        _decode_body_can(msg.data, self.state)
                    elif msg.arbitration_id == CAN_ID_TPMS:
                        _decode_tpms_can(msg.data, self.state)
            except Exception as e:
                print(f"[ZoneB] CAN rx: {e}", file=sys.stderr)

    def run(self) -> None:
        print(f"[ZoneB] Zonal Controller B starting (dry_run={self.dry_run})")
        can_thread = threading.Thread(target=self._can_rx_loop, daemon=True)
        can_thread.start()

        t_body_last = 0.0
        t_tpms_last = 0.0
        CYCLE_BODY_S = 0.050   # 50 ms
        CYCLE_TPMS_S = 0.500   # 500 ms

        while not self._stop.is_set():
            now = time.monotonic()
            with self._lock:
                s = self.state
                if now - t_body_last >= CYCLE_BODY_S:
                    self._send(_build_body_status(s), "BodyStatus")
                    self._send(_build_seatbelt_status(s), "SeatbeltStatus")
                    t_body_last = now
                if now - t_tpms_last >= CYCLE_TPMS_S:
                    self._send(_build_tpms_status(s), "TPMS")
                    t_tpms_last = now
            time.sleep(0.005)

    def stop(self) -> None:
        self._stop.set()


def main() -> None:
    ap = argparse.ArgumentParser(description="Zone B Zonal Controller simulator")
    ap.add_argument("--can-iface", default="vcan0")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    zc = ZonalControllerB(can_iface=args.can_iface, dry_run=args.dry_run)
    try:
        zc.run()
    except KeyboardInterrupt:
        zc.stop()


if __name__ == "__main__":
    main()
