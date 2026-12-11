#!/usr/bin/env python3
"""
ivi_simulator.py — Infotainment HPC simulator

Publishes SOME/IP IVI_HMI service (0x0108):
  - Navigation_Event  (0x8001, 500 ms)
  - Media_Event       (0x8002, 1000 ms)
  - Phone_Event       (0x8003, on-change)

Usage:
    python3 ivi_simulator.py [--dry-run] [--scenario nav|media|phone|combined]
    python3 ivi_simulator.py --interactive  # JSON stdin
"""
from __future__ import annotations
import argparse
import json
import socket
import struct
import threading
import time
import sys
from dataclasses import dataclass, field
from typing import Optional

SOMEIP_SD_MULTICAST = "239.0.0.1"
SOMEIP_SD_PORT      = 30490

SVC_IVI_HMI   = 0x0108
EVT_NAV        = 0x8001
EVT_MEDIA      = 0x8002
EVT_PHONE      = 0x8003


def _someip_header(service_id: int, event_id: int, payload_len: int,
                   session: int = 1) -> bytes:
    length = 8 + payload_len
    return struct.pack(">HHIHH BBBB",
                       service_id, event_id, length,
                       0x0000, session & 0xFFFF,
                       0x01, 0x01, 0x02, 0x00)


def _str_field(s: str, max_len: int) -> bytes:
    encoded = s.encode("utf-8")[:max_len]
    # SOME/IP dynamic-length string: uint16 length prefix + data + null term
    return struct.pack(">H", len(encoded) + 1) + encoded + b'\x00'


@dataclass
class IVIState:
    # Navigation
    nav_active:        bool   = False
    nav_direction:     int    = 0     # 0=None,1=TurnRight,2=TurnLeft,3=Straight,4=UTurn,5=Arrive
    nav_distance_m:    int    = 0
    nav_street:        str    = ""
    nav_dest:          str    = ""
    nav_eta_epoch_s:   int    = 0
    nav_speed_limit:   int    = 0

    # Media
    media_active:  bool  = False
    media_source:  int   = 0     # 0=None,1=BT,2=USB,3=Radio,4=Streaming
    media_track:   str   = ""
    media_artist:  str   = ""
    media_album:   str   = ""
    audio_volume:  int   = 50
    radio_freq_khz: int  = 98500
    radio_station:  str  = "FM 98.5"

    # Phone
    phone_active:  bool  = False
    caller_id:     str   = ""
    call_duration: int   = 0
    bt_connected:  bool  = False
    carplay:       bool  = False
    android_auto:  bool  = False


SCENARIOS = {
    "nav": {
        "nav_active": True,
        "nav_direction": 2,
        "nav_distance_m": 450,
        "nav_street": "Main Street",
        "nav_dest": "Airport Terminal 1",
        "nav_speed_limit": 50
    },
    "media": {
        "media_active": True,
        "media_source": 1,
        "media_track": "Bohemian Rhapsody",
        "media_artist": "Queen",
        "media_album": "A Night at the Opera",
        "audio_volume": 65,
        "bt_connected": True
    },
    "phone": {
        "phone_active": True,
        "caller_id": "John Doe",
        "bt_connected": True
    },
    "combined": {
        "nav_active": True, "nav_direction": 1, "nav_distance_m": 1200,
        "nav_street": "Highway 1", "nav_dest": "City Center",
        "nav_speed_limit": 100,
        "media_active": True, "media_source": 4,
        "media_track": "Drive", "media_artist": "Incubus",
        "audio_volume": 55, "bt_connected": True,
        "phone_active": False
    }
}


class IVISimulator:
    def __init__(self, dry_run: bool = False):
        self.state    = IVIState()
        self.dry_run  = dry_run
        self._stop    = threading.Event()
        self._session = 1
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)

    def apply_scenario(self, name: str) -> None:
        for k, v in SCENARIOS.get(name, {}).items():
            if hasattr(self.state, k):
                setattr(self.state, k, v)
        print(f"[IVI] scenario: {name}")

    def apply_dict(self, d: dict) -> None:
        for k, v in d.items():
            if hasattr(self.state, k):
                setattr(self.state, k, v)

    def _send(self, pdu: bytes, label: str = "") -> None:
        if self.dry_run:
            print(f"[IVI SOMEIP] {label} len={len(pdu)}")
            return
        try:
            self._udp.sendto(pdu, (SOMEIP_SD_MULTICAST, SOMEIP_SD_PORT))
        except OSError as e:
            print(f"[IVI] UDP: {e}", file=sys.stderr)

    def _build_nav_event(self) -> bytes:
        s = self.state
        payload = (struct.pack(">BB II B",
                               1 if s.nav_active else 0,
                               s.nav_direction & 0xFF,
                               s.nav_distance_m,
                               s.nav_eta_epoch_s,
                               s.nav_speed_limit & 0xFF) +
                   _str_field(s.nav_street, 32) +
                   _str_field(s.nav_dest, 32))
        return _someip_header(SVC_IVI_HMI, EVT_NAV, len(payload), self._session) + payload

    def _build_media_event(self) -> bytes:
        s = self.state
        payload = (struct.pack(">BB B I",
                               1 if s.media_active else 0,
                               s.media_source & 0xFF,
                               s.audio_volume & 0xFF,
                               s.radio_freq_khz) +
                   _str_field(s.media_track,  48) +
                   _str_field(s.media_artist, 32) +
                   _str_field(s.media_album,  32) +
                   _str_field(s.radio_station, 16))
        return _someip_header(SVC_IVI_HMI, EVT_MEDIA, len(payload), self._session) + payload

    def _build_phone_event(self) -> bytes:
        s = self.state
        flags = (
            (1 if s.phone_active  else 0) |
            (1 if s.bt_connected  else 0) << 1 |
            (1 if s.carplay       else 0) << 2 |
            (1 if s.android_auto  else 0) << 3
        )
        payload = (struct.pack(">B H", flags, s.call_duration) +
                   _str_field(s.caller_id, 32))
        return _someip_header(SVC_IVI_HMI, EVT_PHONE, len(payload), self._session) + payload

    def run(self) -> None:
        print(f"[IVI] Infotainment simulator starting (dry_run={self.dry_run})")
        t_nav_last   = 0.0
        t_media_last = 0.0
        t_phone_last = 0.0
        prev_phone_flags = -1

        while not self._stop.is_set():
            now = time.monotonic()
            s = self.state
            self._session = (self._session % 0xFFFF) + 1

            if now - t_nav_last >= 0.5:
                self._send(self._build_nav_event(), "Nav")
                t_nav_last = now
                if s.nav_active and s.nav_distance_m > 0:
                    s.nav_distance_m = max(0, s.nav_distance_m - 2)

            if now - t_media_last >= 1.0:
                self._send(self._build_media_event(), "Media")
                t_media_last = now
                if s.phone_active:
                    s.call_duration += 1

            phone_flags = (
                (1 if s.phone_active else 0) |
                (1 if s.bt_connected else 0) << 1
            )
            if phone_flags != prev_phone_flags or now - t_phone_last >= 5.0:
                self._send(self._build_phone_event(), "Phone")
                t_phone_last = now
                prev_phone_flags = phone_flags

            time.sleep(0.05)

    def stop(self) -> None:
        self._stop.set()


def main() -> None:
    ap = argparse.ArgumentParser(description="IVI HPC simulator")
    ap.add_argument("--scenario", default="combined",
                    choices=list(SCENARIOS.keys()) + ["interactive"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    sim = IVISimulator(dry_run=args.dry_run)

    if args.scenario == "interactive":
        def _inp():
            for line in sys.stdin:
                line = line.strip()
                if line:
                    try:
                        sim.apply_dict(json.loads(line))
                    except json.JSONDecodeError as e:
                        print(f"[IVI] JSON: {e}")
        threading.Thread(target=_inp, daemon=True).start()
    else:
        sim.apply_scenario(args.scenario)

    try:
        sim.run()
    except KeyboardInterrupt:
        sim.stop()


if __name__ == "__main__":
    main()
