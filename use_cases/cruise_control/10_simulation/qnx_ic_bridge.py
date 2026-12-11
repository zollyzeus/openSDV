#!/usr/bin/env python3
"""
qnx_ic_bridge.py — live QNX SDP 8.0 CruiseControl ECU -> vcan0 bridge.

Polls the real QNX ECU over DoIP/UDS (DID 0x0101 vehicle speed, DID 0x0102
CC status + target) and republishes the state as real CAN frames on vcan0,
using the exact DBC layout 09_vecu/ic_display/can_decode.c already expects:

    ID 100 (CC_Command)   : CCActive[0|1@1+], CC_SetSpeed[1|8@1+], CC_State[9|4@1+]
    ID 200 (VehicleSpeed) : VehicleSpeed[0|16@1+] factor=0.1
    ID 201 (ActualSpeed)  : ActualSpeed[0|16@1+]  factor=0.1 (mirrors VehicleSpeed;
                             the QNX ECU has no separate "actual vs. commanded" signal)

No changes needed on the receiving side: the SIL IC vECU (QEMU, ic_display.elf)
decodes these IDs directly off vcan0, and — once vcan0 is bridged to can0 via
cangw (see HIL setup) — so does the real Sabre Lite board over physical CAN
(Kvaser Leaf Light v2). This makes the QNX ECU a drop-in alternative SUT for
the same instrument-cluster HMI the rest of openSDV already drives.

Usage:
    python3 qnx_ic_bridge.py [--channel vcan0] [--host localhost] [--port 13400] [--hz 10]
"""
from __future__ import annotations
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
from opensdv.diaglib import DiagSession
import opensdv.core.can_io as can_io


def poll_qnx(session: DiagSession) -> dict:
    speed_resp = session.uds_raw("220101")
    cc_resp = session.uds_raw("220102")
    speed_kph = (speed_resp[3] << 8) | speed_resp[4] if len(speed_resp) >= 5 else 0
    if len(cc_resp) >= 6:
        status = cc_resp[3]
        cc_enabled, cc_active = (status >> 1) & 0x1, status & 0x1
        target_kph = (cc_resp[4] << 8) | cc_resp[5]
    else:
        cc_enabled, cc_active, target_kph = 0, 0, 0

    # VF-064/065/067: nav (DID 0x0110)
    nav_resp = session.uds_raw("220110")
    if len(nav_resp) >= 7:
        nav_mode = nav_resp[3]
        nav_speed_limit = nav_resp[4]
        nav_eta_s = (nav_resp[5] << 8) | nav_resp[6]
    else:
        nav_mode, nav_speed_limit, nav_eta_s = 0, 0, 0

    # VF-103/104/105: EV/battery (DID 0x0111)
    ev_resp = session.uds_raw("220111")
    if len(ev_resp) >= 7:
        ev_range_km = (ev_resp[3] << 8) | ev_resp[4]
        ev_ready = ev_resp[5]
        ev_regen_kw = ev_resp[6] - 256 if ev_resp[6] > 127 else ev_resp[6]
    else:
        ev_range_km, ev_ready, ev_regen_kw = 0, 0, 0

    # VF-130/131/132: HVAC (DID 0x0112)
    hvac_resp = session.uds_raw("220112")
    if len(hvac_resp) >= 6:
        hvac_setpoint_c = hvac_resp[3]
        hvac_fan_speed = hvac_resp[4]
        hvac_ac_on = hvac_resp[5]
    else:
        hvac_setpoint_c, hvac_fan_speed, hvac_ac_on = 22, 0, 0

    return {"speed": speed_kph, "cc_enabled": cc_enabled, "cc_active": cc_active,
            "target": target_kph,
            "nav_mode": nav_mode, "nav_speed_limit": nav_speed_limit, "nav_eta_s": nav_eta_s,
            "ev_range_km": ev_range_km, "ev_ready": ev_ready, "ev_regen_kw": ev_regen_kw,
            "hvac_setpoint_c": hvac_setpoint_c, "hvac_fan_speed": hvac_fan_speed,
            "hvac_ac_on": hvac_ac_on}


def build_frames(state: dict) -> list:
    # CC_State is a single enum (05_model/cc_model.py CcState), not two bits:
    # INACTIVE=0, ACTIVE=1, OVERRIDE=2, FAULT=3, RESUME=4. The QNX ECU only
    # distinguishes enabled vs. active, so map that onto INACTIVE/ACTIVE —
    # there is no "armed but not yet regulating" state to show separately.
    cc_state = 1 if state["cc_active"] else 0
    set_speed = min(state["target"], 255)
    cc_command = ((cc_state & 1) | ((set_speed & 0xFF) << 1) | ((cc_state & 0xF) << 9)).to_bytes(4, "little") + bytes(4)

    speed_raw = min(int(state["speed"] * 10), 0xFFFF)
    vehicle_speed = bytes([speed_raw & 0xFF, speed_raw >> 8, 0, 0, 0, 0, 0, 0])
    actual_speed = vehicle_speed  # QNX ECU has no distinct actual-speed signal

    # 570 NavExtended: NavMode2[0|4], SpeedLimit[4|8], ETASeconds[12|16]
    nav_packed = ((state["nav_mode"] & 0xF) |
                  ((state["nav_speed_limit"] & 0xFF) << 4) |
                  ((state["nav_eta_s"] & 0xFFFF) << 12))
    nav_extended = bytes([nav_packed & 0xFF, (nav_packed >> 8) & 0xFF,
                           (nav_packed >> 16) & 0xFF, (nav_packed >> 24) & 0xFF])

    # 580 EVStatus: ERange_km[0|12], EVReady[12|1], RegenPower_kW[13|7] (offset -50)
    regen_raw = max(0, min(100, state["ev_regen_kw"] + 50))
    ev_packed = ((state["ev_range_km"] & 0xFFF) |
                 ((1 if state["ev_ready"] else 0) << 12) |
                 ((regen_raw & 0x7F) << 13))
    ev_status = bytes([ev_packed & 0xFF, (ev_packed >> 8) & 0xFF, (ev_packed >> 16) & 0xFF, 0])

    # 590 HVACStatus: HvacSetpoint_C[0|8], HvacFanSpeed[8|4], HvacAcOn[12|1]
    hvac_packed = ((state["hvac_setpoint_c"] & 0xFF) |
                   ((state["hvac_fan_speed"] & 0xF) << 8) |
                   ((1 if state["hvac_ac_on"] else 0) << 12))
    hvac_status = bytes([hvac_packed & 0xFF, (hvac_packed >> 8) & 0xFF])

    return [(100, cc_command), (200, vehicle_speed), (201, actual_speed),
            (570, nav_extended), (580, ev_status), (590, hvac_status)]


def main() -> None:
    ap = argparse.ArgumentParser(description="Live QNX ECU -> vcan0 instrument cluster bridge")
    ap.add_argument("--channel", default="vcan0")
    ap.add_argument("--host", default=os.environ.get("QNX_ECU_HOST", "localhost"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("QNX_ECU_DOIP_PORT", "13400")))
    ap.add_argument("--hz", type=float, default=10.0)
    args = ap.parse_args()

    print(f"Connecting to QNX ECU DoIP at {args.host}:{args.port} ...")
    session = DiagSession(args.host, args.port)
    print("Connected. Opening CAN socket on", args.channel)
    can_sock = can_io.open_socket(args.channel)

    period = 1.0 / args.hz
    print(f"Bridging live QNX state -> {args.channel} at {args.hz} Hz. Ctrl-C to stop.")
    try:
        while True:
            t0 = time.monotonic()
            state = poll_qnx(session)
            for can_id, data in build_frames(state):
                can_sock.send(can_io.encode(can_id, data))
            print(f"\rspeed={state['speed']:3d} km/h  cc_enabled={state['cc_enabled']}  "
                  f"cc_active={state['cc_active']}  target={state['target']:3d} km/h   ", end="")
            sys.stdout.flush()
            time.sleep(max(0.0, period - (time.monotonic() - t0)))
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        session.close()
        can_sock.close()


if __name__ == "__main__":
    main()
