#!/usr/bin/env python3
"""
qnx_ic_bridge_demo.py — one-shot recorded demo sequence: drives the live
QNX ECU through disable -> retarget -> re-enable while continuously
mirroring its real state onto vcan0 (see qnx_ic_bridge.py for the frame
format), so the SIL/HIL instrument cluster visibly reacts to real UDS
commands sent to the real ECU, not a canned animation.

Single DoIP connection throughout (the ECU only accepts one at a time).
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
from opensdv.diaglib import DiagSession
import opensdv.core.can_io as can_io

HOST, PORT = "localhost", 13400
HZ = 10
TOTAL_S = 24


def read_state(s: DiagSession) -> dict:
    speed_resp = s.uds_raw("220101")
    cc_resp = s.uds_raw("220102")
    speed_kph = (speed_resp[3] << 8) | speed_resp[4] if len(speed_resp) >= 5 else 0
    if len(cc_resp) >= 6:
        status = cc_resp[3]
        cc_enabled, cc_active = (status >> 1) & 0x1, status & 0x1
        target_kph = (cc_resp[4] << 8) | cc_resp[5]
    else:
        cc_enabled, cc_active, target_kph = 0, 0, 0
    return {"speed": speed_kph, "cc_enabled": cc_enabled, "cc_active": cc_active,
            "target": target_kph}


def push(can_sock, state: dict) -> None:
    cc_state = 1 if state["cc_active"] else 0
    set_speed = min(state["target"], 255)
    cc_command = bytes([cc_state, set_speed, 0, 0, 0, 0, 0, 0])
    speed_raw = min(int(state["speed"] * 10), 0xFFFF)
    vehicle_speed = bytes([speed_raw & 0xFF, speed_raw >> 8, 0, 0, 0, 0, 0, 0])
    can_sock.send(can_io.encode(100, cc_command))
    can_sock.send(can_io.encode(200, vehicle_speed))
    can_sock.send(can_io.encode(201, vehicle_speed))


def main() -> None:
    print(f"Connecting to QNX ECU at {HOST}:{PORT} ...")
    s = DiagSession(HOST, PORT)
    can_sock = can_io.open_socket("vcan0")

    s.uds_raw("1003")  # extended session
    ok = s.security_unlock()
    print("SecurityAccess:", "unlocked" if ok else "FAILED")

    period = 1.0 / HZ
    n_steps = TOTAL_S * HZ
    for i in range(n_steps):
        t0 = time.monotonic()
        t = i / HZ

        if abs(t - 3.0) < period / 2:
            print(f"\n[t={t:4.1f}s] 31 02 00 01  — disable CC")
            s.uds_raw("31020001")
        if abs(t - 9.0) < period / 2:
            print(f"\n[t={t:4.1f}s] 2E 01 02 00 3C  — set target 60 km/h")
            s.uds_raw("2E0102003C")
        if abs(t - 10.0) < period / 2:
            print(f"\n[t={t:4.1f}s] 31 01 00 01  — re-enable CC")
            s.uds_raw("31010001")

        state = read_state(s)
        push(can_sock, state)
        print(f"\r[t={t:4.1f}s] speed={state['speed']:3d} km/h  "
              f"cc_enabled={state['cc_enabled']}  cc_active={state['cc_active']}  "
              f"target={state['target']:3d} km/h   ", end="")
        sys.stdout.flush()
        time.sleep(max(0.0, period - (time.monotonic() - t0)))

    print("\nDemo sequence complete.")
    s.close()
    can_sock.close()


if __name__ == "__main__":
    main()
