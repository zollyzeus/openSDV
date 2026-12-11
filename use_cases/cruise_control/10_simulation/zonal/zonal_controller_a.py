#!/usr/bin/env python3
"""
zonal_controller_a.py — Zone A: Front/Powertrain/Chassis Zonal Controller

Bridges CAN legacy ECUs (PowertrainECU, ChassisECU, ADAS_ECU) to the
Ethernet/SOME/IP backbone.

Signal flow:
  CAN vcan0 (0x0C0 engine, 0x1A0 speed, 0x1D0 powertrain,
             0x150 safety, 0x1B0 CC, 0x280 body-cfg)
      └─► gateway translate
              └─► SOME/IP multicast UDP 239.0.0.1:30490
                    Services: VehicleDynamics (0x0101)
                               PowertrainStatus (0x0102)
                               SafetyWarnings   (0x0103)
                               ADAS_Status      (0x0106)

Runs alongside ic_signal_sim.py (which puts CAN frames onto vcan0).
In simulation mode (--dry-run) it prints SOME/IP PDU summaries instead.

Usage:
    python3 zonal_controller_a.py [--dry-run] [--can-iface vcan0]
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

try:
    import can
    CAN_AVAILABLE = True
except ImportError:
    CAN_AVAILABLE = False
    print("[ZoneA] python-can not installed; CAN receive disabled", file=sys.stderr)

# ── SOME/IP constants ─────────────────────────────────────────────────────────
SOMEIP_SD_MULTICAST = "239.0.0.1"
SOMEIP_SD_PORT      = 30490
ZONAL_A_UNICAST_IP  = "192.168.10.20"
ZONAL_A_UDP_PORT    = 30510

SVC_VEHICLE_DYN  = 0x0101
SVC_POWERTRAIN   = 0x0102
SVC_SAFETY_WARN  = 0x0103
SVC_ADAS         = 0x0106
SVC_CHARGE_MGMT  = 0x010B

EVT_VEH_DYN      = 0x8001
EVT_PTRAIN       = 0x8001
EVT_SAFETY       = 0x8001
EVT_ADAS         = 0x8001

SOMEIP_HDR_FMT = ">HHHBBBBII"   # service_id, method_id, length, client, session, proto, iface_ver, msg_type, ret_code
SOMEIP_HDR_LEN = 16

# ── CAN message IDs (from ic_cluster.dbc) ────────────────────────────────────
CAN_ID_ENGINE     = 0x0C0
CAN_ID_SPEED      = 0x1A0
CAN_ID_POWERTRAIN = 0x1D0
CAN_ID_SAFETY     = 0x150
CAN_ID_CC         = 0x1B0
CAN_ID_BODY_CFG   = 0x280
CAN_ID_EV_CHARGE  = 0x600   # EV charge management (ic_signal_sim.py)


@dataclass
class ZoneAState:
    # VehicleDynamics
    vehicle_speed_kmh: float = 0.0
    engine_rpm:        float = 800.0
    wheel_fl: float = 0.0
    wheel_fr: float = 0.0
    wheel_rl: float = 0.0
    wheel_rr: float = 0.0
    gear: int = 0
    shift_pos: int = -2
    drive_mode: int = 0
    fuel_cons_inst: float = 10.0
    fuel_cons_avg:  float = 8.5
    odometer_km:    float = 12345.0
    trip_a_km:      float = 0.0
    trip_b_km:      float = 0.0

    # PowertrainStatus
    coolant_temp_c:   float = 20.0
    oil_pressure_mbar: float = 400.0
    oil_level:         int = 0
    fuel_pct:          float = 75.0
    dist_to_empty_km:  float = 350.0
    batt_mv:           int = 14200
    charging_status:   int = 0
    mil_request:       int = 0
    fuel_cap_status:   int = 0
    water_in_fuel:     bool = False

    # SafetyWarnings
    abs_fault:        bool = False
    abs_active:       bool = False
    esc_active:       bool = False
    esc_off:          bool = False
    srs_fault:        bool = False
    airbag_enabled:   bool = True
    brake_fault:      bool = False
    brake_fluid_pct:  int = 100
    parking_brake:    bool = False
    steering_fault:   bool = False

    # ADAS
    cc_active:    bool = False
    cc_set_speed: int = 0
    cc_state:     int = 0
    lka_active:   bool = False
    ldw_left:     bool = False
    ldw_right:    bool = False
    fcw_warning:  bool = False
    fcw_ttc_ms:   int = 9999
    aeb_active:   bool = False
    aeb_triggered: bool = False
    bsd_left:     bool = False
    bsd_right:    bool = False
    tsr_speed:    int = 0

    # EV / ChargeManagement (from CAN 0x600, published as SOME/IP 0x010B)
    soc_pct:         float = 80.0
    charge_state:    int   = 0      # 0=Idle,1=AC,2=AC_L2,3=DC,4=V2G,5=Fault
    charge_power_w:  int   = 0
    charge_eta_s:    int   = 0
    ev_flags:        int   = 0x03   # bit0=ev_ready, bit1=hv_interlock_ok
    hv_temp_c:       int   = 25
    regen_power_w:   int   = 0
    erange_km:       int   = 350
    motor_power_w:   int   = 0

    # timestamps for stale-signal detection
    _t_speed:    float = field(default_factory=time.monotonic)
    _t_engine:   float = field(default_factory=time.monotonic)
    _t_safety:   float = field(default_factory=time.monotonic)
    _t_cc:       float = field(default_factory=time.monotonic)


def _decode_speed(data: bytes, state: ZoneAState) -> None:
    if len(data) < 6:
        return
    spd_raw = struct.unpack_from(">H", data, 0)[0]
    ws_raw  = struct.unpack_from(">H", data, 2)[0]
    state.vehicle_speed_kmh = spd_raw * 0.01
    state.wheel_fl = ws_raw * 0.01
    state.wheel_fr = ws_raw * 0.01
    state.wheel_rl = ws_raw * 0.01
    state.wheel_rr = ws_raw * 0.01
    state._t_speed = time.monotonic()


def _decode_engine(data: bytes, state: ZoneAState) -> None:
    if len(data) < 6:
        return
    rpm_raw, fc_raw, ct_raw, op_raw = struct.unpack_from(">HHBB", data, 0)
    state.engine_rpm       = rpm_raw * 0.25
    state.fuel_cons_inst   = fc_raw * 0.01
    state.coolant_temp_c   = ct_raw - 40
    state.oil_pressure_mbar = op_raw * 4
    state._t_engine = time.monotonic()


def _decode_powertrain(data: bytes, state: ZoneAState) -> None:
    if len(data) < 4:
        return
    gear_raw = data[0]
    state.gear      = gear_raw & 0xF
    state.shift_pos = (gear_raw >> 4) & 0xF
    avg_fc_raw = struct.unpack_from(">H", data, 2)[0]
    state.fuel_cons_avg = avg_fc_raw * 0.01


def _decode_safety(data: bytes, state: ZoneAState) -> None:
    if len(data) < 2:
        return
    b0, b1 = data[0], data[1]
    state.abs_fault      = bool(b0 & 0x01)
    state.abs_active     = bool(b0 & 0x02)
    state.esc_active     = bool(b0 & 0x04)
    state.esc_off        = bool(b0 & 0x08)
    state.srs_fault      = bool(b0 & 0x10)
    state.airbag_enabled = bool(b0 & 0x40)
    state.brake_fault    = bool(b1 & 0x01)
    state.parking_brake  = bool(b1 & 0x04)
    state._t_safety = time.monotonic()


def _decode_cc(data: bytes, state: ZoneAState) -> None:
    if len(data) < 3:
        return
    state.cc_active    = bool(data[0] & 0x01)
    state.cc_set_speed = data[1]
    state.cc_state     = data[2] & 0x0F
    state._t_cc = time.monotonic()


def _decode_body_cfg(data: bytes, state: ZoneAState) -> None:
    if len(data) < 1:
        return
    state.drive_mode = data[0] & 0x0F
    state.mil_request = (data[0] >> 4) & 0x03


def _decode_ev_charge(data: bytes, state: ZoneAState) -> None:
    """Decode CAN 0x600 EV charge payload (20 bytes from ic_signal_sim)."""
    if len(data) < 16:
        return
    state.charge_state   = data[0]
    state.charge_power_w = int.from_bytes(data[1:5], "big")
    state.charge_eta_s   = int.from_bytes(data[5:9], "big")
    state.ev_flags       = data[9]
    state.soc_pct        = data[10]
    state.hv_temp_c      = data[11]
    state.regen_power_w  = (data[12] << 8) | data[13]
    state.erange_km      = (data[14] << 8) | data[15]
    if len(data) >= 19:
        state.motor_power_w = (data[17] << 8) | data[18]


# ── SOME/IP PDU builder ───────────────────────────────────────────────────────

def _someip_header(service_id: int, event_id: int, payload_len: int,
                   session: int = 1) -> bytes:
    # SOME/IP header: service_id(2) method_id(2) length(4)
    #                 client_id(2) session_id(2) protocol_ver(1) iface_ver(1) msg_type(1) ret_code(1)
    length = 8 + payload_len   # length field covers from client_id onward
    return struct.pack(">HHIHH BBBB",
                       service_id, event_id, length,
                       0x0000, session & 0xFFFF,
                       0x01, 0x01, 0x02, 0x00)  # proto=1, iface=1, type=NOTIFICATION(0x02), rc=0


def _build_vehicle_dynamics(s: ZoneAState) -> bytes:
    payload = struct.pack(">HH HHHH B b B HH IH H",
        int(s.vehicle_speed_kmh / 0.01) & 0xFFFF,
        int(s.engine_rpm / 0.25) & 0xFFFF,
        int(s.wheel_fl / 0.01) & 0xFFFF,
        int(s.wheel_fr / 0.01) & 0xFFFF,
        int(s.wheel_rl / 0.01) & 0xFFFF,
        int(s.wheel_rr / 0.01) & 0xFFFF,
        s.gear & 0xFF,
        s.shift_pos & 0x7F,
        s.drive_mode & 0xFF,
        int(s.fuel_cons_inst / 0.01) & 0xFFFF,
        int(s.fuel_cons_avg  / 0.01) & 0xFFFF,
        int(s.odometer_km / 0.001) & 0xFFFFFFFF,
        int(s.trip_a_km / 0.1) & 0xFFFF,
        int(s.trip_b_km / 0.1) & 0xFFFF,
    )
    return _someip_header(SVC_VEHICLE_DYN, EVT_VEH_DYN, len(payload)) + payload


def _build_powertrain_status(s: ZoneAState) -> bytes:
    payload = struct.pack(">h B B B H H H H B B",
        int(s.coolant_temp_c) & 0x7FFF,
        s.oil_level & 0xFF,
        int(s.fuel_pct / 0.4) & 0xFF,
        0,   # padding
        int(s.dist_to_empty_km / 0.1) & 0xFFFF,
        s.batt_mv & 0xFFFF,
        int(s.oil_pressure_mbar / 4) & 0xFFFF,
        0,   # reserved
        s.mil_request & 0xFF,
        (s.fuel_cap_status & 0x03) | ((1 if s.water_in_fuel else 0) << 2),
    )
    return _someip_header(SVC_POWERTRAIN, EVT_PTRAIN, len(payload)) + payload


def _build_safety_warnings(s: ZoneAState) -> bytes:
    flags0 = (
        (1 if s.abs_fault       else 0) |
        (1 if s.abs_active      else 0) << 1 |
        (1 if s.esc_active      else 0) << 2 |
        (1 if s.esc_off         else 0) << 3 |
        (1 if s.srs_fault       else 0) << 4 |
        (1 if s.airbag_enabled  else 0) << 5 |
        (1 if s.brake_fault     else 0) << 6 |
        (1 if s.parking_brake   else 0) << 7
    )
    flags1 = (1 if s.steering_fault else 0)
    payload = struct.pack(">BB B",
        flags0, flags1, s.brake_fluid_pct & 0xFF)
    return _someip_header(SVC_SAFETY_WARN, EVT_SAFETY, len(payload)) + payload


def _build_charge_management(s: ZoneAState, session: int) -> bytes:
    """Build SOME/IP 0x010B ChargeStatus_Event payload (200 ms cycle)."""
    soc_raw = max(0, min(100, int(s.soc_pct)))
    payload = bytes([
        s.charge_state & 0xFF,
        (s.charge_power_w >> 24) & 0xFF,
        (s.charge_power_w >> 16) & 0xFF,
        (s.charge_power_w >>  8) & 0xFF,
        (s.charge_power_w      ) & 0xFF,
        (s.charge_eta_s >> 24) & 0xFF,
        (s.charge_eta_s >> 16) & 0xFF,
        (s.charge_eta_s >>  8) & 0xFF,
        (s.charge_eta_s      ) & 0xFF,
        s.ev_flags & 0xFF,
        soc_raw,
        s.hv_temp_c & 0x7F,
        (s.regen_power_w >> 8) & 0xFF,
        s.regen_power_w & 0xFF,
        (s.erange_km >> 8) & 0xFF,
        s.erange_km & 0xFF,
        (s.motor_power_w >> 8) & 0xFF,
        s.motor_power_w & 0xFF,
        0, 0,
    ])
    return _someip_header(SVC_CHARGE_MGMT, 0x8001, len(payload), session) + payload


def _build_adas_status(s: ZoneAState) -> bytes:
    flags = (
        (1 if s.cc_active     else 0) |
        (1 if s.lka_active    else 0) << 1 |
        (1 if s.ldw_left      else 0) << 2 |
        (1 if s.ldw_right     else 0) << 3 |
        (1 if s.fcw_warning   else 0) << 4 |
        (1 if s.aeb_active    else 0) << 5 |
        (1 if s.aeb_triggered else 0) << 6 |
        (1 if s.bsd_left      else 0) << 7
    )
    flags2 = (1 if s.bsd_right else 0)
    payload = struct.pack(">BB BB H B B",
        flags, flags2,
        s.cc_set_speed & 0xFF,
        s.cc_state & 0xFF,
        s.fcw_ttc_ms & 0xFFFF,
        s.tsr_speed & 0xFF,
        0)
    return _someip_header(SVC_ADAS, EVT_ADAS, len(payload)) + payload


# ── Main gateway loop ─────────────────────────────────────────────────────────

class ZonalControllerA:
    def __init__(self, can_iface: str = "vcan0", dry_run: bool = False):
        self.state    = ZoneAState()
        self.dry_run  = dry_run
        self._stop    = threading.Event()
        self._session = 1
        self._lock    = threading.Lock()

        # CAN receiver
        self._can_bus = None
        if not dry_run and CAN_AVAILABLE:
            try:
                self._can_bus = can.interface.Bus(can_iface, bustype="socketcan")
            except Exception as e:
                print(f"[ZoneA] CAN open failed: {e}; dry-run CAN", file=sys.stderr)

        # UDP sender for SOME/IP
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)

    def _send_someip(self, pdu: bytes, label: str = "") -> None:
        if self.dry_run:
            print(f"[ZoneA SOMEIP] {label} len={len(pdu)} svc={pdu[0]:02x}{pdu[1]:02x} "
                  f"evt={pdu[2]:02x}{pdu[3]:02x}")
            return
        try:
            self._udp.sendto(pdu, (SOMEIP_SD_MULTICAST, SOMEIP_SD_PORT))
        except OSError as e:
            print(f"[ZoneA] UDP send error: {e}", file=sys.stderr)

    def _can_rx_loop(self) -> None:
        if not self._can_bus:
            return
        while not self._stop.is_set():
            try:
                msg = self._can_bus.recv(timeout=0.1)
                if msg is None:
                    continue
                with self._lock:
                    if   msg.arbitration_id == CAN_ID_SPEED:
                        _decode_speed(msg.data, self.state)
                    elif msg.arbitration_id == CAN_ID_ENGINE:
                        _decode_engine(msg.data, self.state)
                    elif msg.arbitration_id == CAN_ID_POWERTRAIN:
                        _decode_powertrain(msg.data, self.state)
                    elif msg.arbitration_id == CAN_ID_SAFETY:
                        _decode_safety(msg.data, self.state)
                    elif msg.arbitration_id == CAN_ID_CC:
                        _decode_cc(msg.data, self.state)
                    elif msg.arbitration_id == CAN_ID_BODY_CFG:
                        _decode_body_cfg(msg.data, self.state)
                    elif msg.arbitration_id == CAN_ID_EV_CHARGE:
                        _decode_ev_charge(msg.data, self.state)
            except Exception as e:
                print(f"[ZoneA] CAN rx error: {e}", file=sys.stderr)

    def run(self) -> None:
        print(f"[ZoneA] Zonal Controller A starting "
              f"(dry_run={self.dry_run}, CAN={'vcan0' if self._can_bus else 'N/A'})")

        can_thread = threading.Thread(target=self._can_rx_loop, daemon=True)
        can_thread.start()

        t_dyn_last    = 0.0
        t_pt_last     = 0.0
        t_safe_last   = 0.0
        t_adas_last   = 0.0
        t_charge_last = 0.0

        CYCLE_DYN_S    = 0.010   # VehicleDynamics: 10 ms
        CYCLE_PT_S     = 0.100   # PowertrainStatus: 100 ms
        CYCLE_SAFE_S   = 0.020   # SafetyWarnings: 20 ms
        CYCLE_ADAS_S   = 0.020   # ADAS: 20 ms
        CYCLE_CHARGE_S = 0.200   # ChargeManagement: 200 ms

        while not self._stop.is_set():
            now = time.monotonic()
            with self._lock:
                s = self.state  # reference under lock

                if now - t_dyn_last >= CYCLE_DYN_S:
                    self._send_someip(_build_vehicle_dynamics(s), "VehicleDynamics")
                    t_dyn_last = now
                    self._session = (self._session % 0xFFFF) + 1

                if now - t_pt_last >= CYCLE_PT_S:
                    self._send_someip(_build_powertrain_status(s), "PowertrainStatus")
                    t_pt_last = now

                if now - t_safe_last >= CYCLE_SAFE_S:
                    self._send_someip(_build_safety_warnings(s), "SafetyWarnings")
                    t_safe_last = now

                if now - t_adas_last >= CYCLE_ADAS_S:
                    self._send_someip(_build_adas_status(s), "ADAS_Status")
                    t_adas_last = now

                if now - t_charge_last >= CYCLE_CHARGE_S:
                    self._send_someip(
                        _build_charge_management(s, self._session),
                        "ChargeManagement")
                    t_charge_last = now

            time.sleep(0.001)

    def stop(self) -> None:
        self._stop.set()


def main() -> None:
    ap = argparse.ArgumentParser(description="Zone A Zonal Controller simulator")
    ap.add_argument("--can-iface", default="vcan0")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    zc = ZonalControllerA(can_iface=args.can_iface, dry_run=args.dry_run)
    try:
        zc.run()
    except KeyboardInterrupt:
        zc.stop()


if __name__ == "__main__":
    main()
