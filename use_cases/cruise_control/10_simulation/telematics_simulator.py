#!/usr/bin/env python3
"""
telematics_simulator.py — Telematics HPC simulator

Publishes SOME/IP Telematics service (0x0109):
  - Telematics_Event (0x8001, 5000 ms)
  Responds to GetOTAStatus method (0x0001) requests.

Usage:
    python3 telematics_simulator.py [--dry-run] [--scenario idle|ota_download|ota_install]
"""
from __future__ import annotations
import argparse
import socket
import struct
import threading
import time
import sys
from dataclasses import dataclass

SOMEIP_SD_MULTICAST = "239.0.0.1"
SOMEIP_SD_PORT      = 30490

SVC_TELEMATICS  = 0x0109
EVT_TELEMATICS  = 0x8001
METHOD_OTA_STATUS = 0x0001

SVC_V2X          = 0x010C
EVT_ECALL        = 0x8001   # on-change, 30 s TTL
EVT_GLOSA        = 0x8002   # 500 ms, 2 s TTL
EVT_ROAD_HAZARD  = 0x8003   # on-detect, 2 s TTL


def _someip_header(service_id: int, event_id: int, payload_len: int,
                   session: int = 1) -> bytes:
    length = 8 + payload_len
    return struct.pack(">HHIHH BBBB",
                       service_id, event_id, length,
                       0x0000, session & 0xFFFF,
                       0x01, 0x01, 0x02, 0x00)


@dataclass
class V2XState:
    # eCall (VF-116, EU Reg 2015/758 mandatory)
    ecall_active:      bool  = False
    ecall_triggered:   bool  = False
    ecall_msd_sent:    bool  = False
    ecall_psap_connected: bool = False

    # GLOSA — Green Light Optimal Speed Advisory (VF-117)
    glosa_active:      bool  = False
    glosa_speed_kmh:   int   = 0     # advisory approach speed
    glosa_ttl_s:       int   = 0     # seconds until phase change
    glosa_signal_id:   int   = 0

    # Road Hazard IMA (VF-118)
    hazard_active:     bool  = False
    hazard_type:       int   = 0     # 0=None,1=Accident,2=SlipRoad,3=Obstruction
    hazard_lat:        float = 0.0
    hazard_lon:        float = 0.0
    hazard_ttl_s:      int   = 0


@dataclass
class TelematicsState:
    ota_active:    bool  = False
    ota_progress:  int   = 0
    ota_state:     int   = 0    # 0=Idle,1=DL,2=Verify,3=Install,4=Complete,5=Fail
    signal_strength: int = 85
    network_type:  int   = 2    # 0=None,1=LTE,2=5G
    gps_valid:     bool  = True
    gps_lat:       float = 37.7749
    gps_lon:       float = -122.4194
    _version:      str   = "2.4.1"


SCENARIOS = {
    "idle": {"ota_active": False, "ota_state": 0, "ota_progress": 0},
    "ota_download": {
        "ota_active": True, "ota_state": 1, "ota_progress": 35,
        "signal_strength": 90, "network_type": 2
    },
    "ota_install": {
        "ota_active": True, "ota_state": 3, "ota_progress": 72
    }
}

V2X_SCENARIOS = {
    "glosa": {
        "glosa_active": True, "glosa_speed_kmh": 42, "glosa_ttl_s": 8, "glosa_signal_id": 1021
    },
    "ecall": {
        "ecall_active": True, "ecall_triggered": True, "ecall_msd_sent": True,
        "ecall_psap_connected": False
    },
    "hazard": {
        "hazard_active": True, "hazard_type": 1, "hazard_lat": 37.7752,
        "hazard_lon": -122.4197, "hazard_ttl_s": 30
    },
}


class TelematicsSimulator:
    def __init__(self, dry_run: bool = False):
        self.state    = TelematicsState()
        self.v2x      = V2XState()
        self.dry_run  = dry_run
        self._stop    = threading.Event()
        self._session = 1
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)

    def apply_scenario(self, name: str) -> None:
        for k, v in SCENARIOS.get(name, {}).items():
            if hasattr(self.state, k):
                setattr(self.state, k, v)
        for k, v in V2X_SCENARIOS.get(name, {}).items():
            if hasattr(self.v2x, k):
                setattr(self.v2x, k, v)
        print(f"[Telematics] scenario: {name}")

    def _send(self, pdu: bytes, label: str = "") -> None:
        if self.dry_run:
            print(f"[Telematics SOMEIP] {label} len={len(pdu)}")
            return
        try:
            self._udp.sendto(pdu, (SOMEIP_SD_MULTICAST, SOMEIP_SD_PORT))
        except OSError as e:
            print(f"[Telematics] UDP: {e}", file=sys.stderr)

    def _build_ecall_event(self) -> bytes:
        v = self.v2x
        flags = (
            (1 if v.ecall_active        else 0) |
            (1 if v.ecall_triggered     else 0) << 1 |
            (1 if v.ecall_msd_sent      else 0) << 2 |
            (1 if v.ecall_psap_connected else 0) << 3
        )
        s = self.state
        lat_b = struct.pack(">f", s.gps_lat)
        lon_b = struct.pack(">f", s.gps_lon)
        payload = bytes([flags, 0]) + lat_b + lon_b
        return _someip_header(SVC_V2X, EVT_ECALL, len(payload), self._session) + payload

    def _build_glosa_event(self) -> bytes:
        v = self.v2x
        flags = (1 if v.glosa_active else 0)
        payload = struct.pack(">BB BB H H",
                              flags, v.glosa_speed_kmh & 0xFF,
                              v.glosa_ttl_s & 0xFF, 0,
                              v.glosa_signal_id & 0xFFFF, 0)
        return _someip_header(SVC_V2X, EVT_GLOSA, len(payload), self._session) + payload

    def _build_road_hazard_event(self) -> bytes:
        v = self.v2x
        flags = (1 if v.hazard_active else 0)
        lat_b = struct.pack(">f", v.hazard_lat)
        lon_b = struct.pack(">f", v.hazard_lon)
        payload = bytes([flags, v.hazard_type & 0xFF, v.hazard_ttl_s & 0xFF, 0]) + lat_b + lon_b
        return _someip_header(SVC_V2X, EVT_ROAD_HAZARD, len(payload), self._session) + payload

    def _build_telematics_event(self) -> bytes:
        s = self.state
        flags = (
            (1 if s.ota_active  else 0) |
            (1 if s.gps_valid   else 0) << 1
        )
        # IEEE 754 float32 for lat/lon
        lat_bytes = struct.pack(">f", s.gps_lat)
        lon_bytes = struct.pack(">f", s.gps_lon)
        payload = struct.pack(">BB BB",
                              flags, s.ota_progress & 0xFF,
                              s.ota_state & 0xFF,
                              s.signal_strength & 0xFF) + \
                  struct.pack(">B", s.network_type & 0xFF) + \
                  lat_bytes + lon_bytes
        return _someip_header(SVC_TELEMATICS, EVT_TELEMATICS, len(payload),
                              self._session) + payload

    def run(self) -> None:
        print(f"[Telematics] simulator starting (dry_run={self.dry_run})")
        t_telematics = 0.0
        t_glosa      = 0.0
        t_ecall_last = -1.0   # only resend on change
        CYCLE_TELEM_S = 5.0
        CYCLE_GLOSA_S = 0.5

        while not self._stop.is_set():
            now = time.monotonic()
            self._session = (self._session % 0xFFFF) + 1

            if now - t_telematics >= CYCLE_TELEM_S:
                self._send(self._build_telematics_event(), "Telematics")
                t_telematics = now
                s = self.state
                # simulate OTA progress
                if s.ota_active and s.ota_state in (1, 2, 3):
                    s.ota_progress = min(100, s.ota_progress + 5)
                    if s.ota_progress >= 100:
                        s.ota_state = 4
                        s.ota_active = False
                        print("[Telematics] OTA complete")

            # V2X — GLOSA at 500 ms
            if self.v2x.glosa_active and now - t_glosa >= CYCLE_GLOSA_S:
                self._send(self._build_glosa_event(), "V2X/GLOSA")
                t_glosa = now
                # tick TTL down
                if self.v2x.glosa_ttl_s > 0:
                    self.v2x.glosa_ttl_s -= 1
                    if self.v2x.glosa_ttl_s == 0:
                        self.v2x.glosa_active = False

            # V2X — eCall on-change
            if self.v2x.ecall_triggered and t_ecall_last < 0:
                self._send(self._build_ecall_event(), "V2X/eCall")
                t_ecall_last = now
                if not self.v2x.ecall_psap_connected:
                    self.v2x.ecall_psap_connected = True   # simulate connect after first send

            # V2X — Road Hazard on-detect (send once per active event, then clear)
            if self.v2x.hazard_active and self.v2x.hazard_ttl_s > 0:
                self._send(self._build_road_hazard_event(), "V2X/RoadHazard")
                self.v2x.hazard_ttl_s -= 1
                if self.v2x.hazard_ttl_s <= 0:
                    self.v2x.hazard_active = False

            time.sleep(0.5)

    def stop(self) -> None:
        self._stop.set()


def main() -> None:
    ap = argparse.ArgumentParser(description="Telematics HPC simulator")
    ap.add_argument("--scenario", default="idle",
                    choices=list(SCENARIOS.keys()))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    sim = TelematicsSimulator(dry_run=args.dry_run)
    sim.apply_scenario(args.scenario)
    try:
        sim.run()
    except KeyboardInterrupt:
        sim.stop()


if __name__ == "__main__":
    main()
