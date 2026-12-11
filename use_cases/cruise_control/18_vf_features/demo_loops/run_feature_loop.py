#!/usr/bin/env python3
"""
run_feature_loop.py — drives the IC cluster through a single demo loop (one
visual theme, the existing PyQt-classic layout) that steps through all 4
new vehicle features plus the base cruise-control/speed/RPM readouts, each
step changing the live CAN signals so the on-screen transition is real, not
staged. Used to capture the hackathon submission video on both targets:

  SIL (QEMU):        --channel vcan0   (default)
                     --uart /tmp/cc_ic_uart.sock  (UART fallback for SIL)
  HIL (Sabre Lite):  --channel can0    (run on the board, or against a
                      SocketCAN bridge to its physical bus)

Plain python-can + cantools choreography (demo staging, not a pass/fail
test — see 18_vf_features/*/run_*.py for the CAPL-based feature tests).
"""
import argparse
import os
import socket as _socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DBC_PATH = os.path.join(HERE, "..", "..", "02_network_db", "cruise_control.dbc")

import can  # noqa: E402
import cantools  # noqa: E402

# ── UART transport (SIL fallback when kvaser_pci not available) ──────────────

_uart_sock = None

def uart_connect(path: str, timeout_s: float = 15.0):
    global _uart_sock
    s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            s.connect(path)
            _uart_sock = s
            return
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() > deadline:
                raise TimeoutError(f"UART socket not ready: {path}")
            time.sleep(0.3)

def uart_send_line(line: str):
    if _uart_sock:
        try:
            _uart_sock.sendall((line + "\n").encode())
        except BrokenPipeError:
            pass

# Persistent UART state: only fields explicitly sent by a step override;
# everything else carries over (mirrors CAN hold-last).
_uart_state: dict = {
    "V": 0, "A": 0, "S": 0, "B": 0, "P": 0.0, "T": 0,
    "H": "IDLE", "D": 0, "F": 0, "L": 0, "R": 0, "X": 0,
    "N": 800, "G": 0, "K": "0", "Z": 15, "M": 1, "E": 1, "Q": 0,
}

def uart_send_step(step: dict):
    st = _uart_state
    st["V"] = step["speed"]
    st["S"] = step["cc_state"]
    st["T"] = step["set_speed"]
    st["N"] = step["rpm"]
    st["G"] = 0 if step["speed"] == 0 else 1

    tel = step.get("telltales")
    if tel is not None:
        mask = (tel.get("ABSFault", 0)         |
                tel.get("ESCActive", 0)  << 1  |
                tel.get("TPMSFault", 0)  << 2  |
                tel.get("HSAActive", 0)  << 3  |
                tel.get("RearFog",   0)  << 4  |
                tel.get("FrontFog",  0)  << 5)
        st["m"] = mask

    nav = step.get("nav")
    if nav is not None:
        st["Z"] = nav.get("NavMode2", st.get("Z", 0))
        st["C"] = nav.get("SpeedLimit", 0)
        st["I"] = nav.get("ETASeconds", 0)
        st["d"] = nav.get("NavDistance_m", 0)

    ev = step.get("ev")
    if ev is not None:
        st["e"] = ev.get("ERange_km", 0)
        st["y"] = (1 if ev.get("EVReady", 0) else 0) | (st.get("y", 0) & 0xFE)
        st["r"] = ev.get("RegenPower_kW", 0)

    hvac = step.get("hvac")
    if hvac is not None:
        st["x"] = hvac.get("HvacSetpoint_C", 22)
        st["z"] = hvac.get("HvacFanSpeed", 2)
        y_prev = st.get("y", 0)
        st["y"] = (y_prev & 1) | ((1 if hvac.get("HvacAcOn", 0) else 0) << 1)
        st["J"] = hvac.get("AmbientTemp_C", 24)

    lane = step.get("lane")
    if lane is not None:
        l = (1 if lane.get("LKA_Active", 0) else 0) | \
            (1 if lane.get("LDW_Left",   0) else 0) << 1 | \
            (1 if lane.get("LDW_Right",  0) else 0) << 2
        st["l"] = l
        st["o"] = lane.get("LaneOffset_cm", 0)

    warn = step.get("warn")
    if warn is not None:
        st["w"] = warn.get("WarnActive", 0)
        st["c"] = warn.get("WarnCode", 0)
        st["q"] = warn.get("WarnPriority", 0)
        st["k"] = warn.get("WarnCategory", 0)
        st["j"] = warn.get("WarnCount", 1)
        st["i"] = warn.get("WarnIndex", 0)

    trip = step.get("trip")
    if trip is not None:
        st["a"] = trip.get("TripDist_m", 0)
        st["b"] = trip.get("AvgSpeed_kph", 0)
        st["f"] = trip.get("FuelEcon_dL100", 0.0)
        st["g"] = trip.get("TripTime_s", 0)

    maint = step.get("maint")
    if maint is not None:
        st["s"] = maint.get("ServiceDue_km", 0)
        st["u"] = maint.get("OilLife_pct", 100)

    media = step.get("media")
    if media is not None:
        st["p"] = media.get("MediaPlayState", 0)
        st["v"] = media.get("MediaVolume", 0)
        st["t"] = media.get("MediaTrackID", 0)

    safety = step.get("safety")
    if safety is not None:
        n = ((1 - safety.get("SeatbeltDriver", 1)) & 1) | \
            ((1 - safety.get("SeatbeltPass",   1)) & 1) << 1 | \
            (safety.get("DoorFL",     0) << 2) | \
            (safety.get("DoorFR",     0) << 3) | \
            (safety.get("DoorRL",     0) << 4) | \
            (safety.get("DoorRR",     0) << 5) | \
            (safety.get("TrunkOpen",  0) << 6) | \
            (safety.get("AirbagFault",0) << 7)
        st["n"] = f"{n:X}"

    vi = step.get("vehicle_info")
    if vi is not None:
        st["O"] = vi.get("Odometer_km", 0)
        st["h"] = vi.get("Heading_deg", 0)

    parts = []
    for k in sorted(st.keys()):
        v = st[k]
        if isinstance(v, float):
            parts.append(f"{k}:{v:.2f}")
        else:
            parts.append(f"{k}:{v}")
    uart_send_line(" ".join(parts))


def send_cc_command_raw(bus, cc_state: int, set_speed: int):
    """Pack CC_Command (ID 100) per cruise_control.dbc: CCActive[0|1], CC_SetSpeed[1|8], CC_State[9|4]."""
    raw = (1 if cc_state else 0) | ((set_speed & 0xFF) << 1) | ((cc_state & 0xF) << 9)
    bus.send(can.Message(arbitration_id=0x64, data=raw.to_bytes(4, "little"), is_extended_id=False))


def send(db, bus, name, values):
    msg = db.get_message_by_name(name)
    bus.send(can.Message(arbitration_id=msg.frame_id, data=msg.encode(values),
                          is_extended_id=False))


# Each step only changes the fields relevant to the feature(s) it's
# introducing; everything already set by a previous step stays live (the
# ECU/HMI holds the last value for any signal it isn't re-sent), so the
# cluster visibly accumulates state across the loop rather than resetting.
STEPS = [
    dict(
        label="1/6 — Idle baseline",
        hold=5,
        speed=0, cc_state=0, set_speed=0, rpm=800,
        telltales=dict(ABSFault=0, ESCActive=0, TPMSFault=0, HSAActive=0, RearFog=0, FrontFog=0),
        nav=dict(NavMode2=0, SpeedLimit=0, ETASeconds=0, NavDistance_m=0),
        ev=dict(ERange_km=212, EVReady=1, RegenPower_kW=0),
        hvac=dict(HvacSetpoint_C=22, HvacFanSpeed=2, HvacAcOn=1, AmbientTemp_C=24),
    ),
    dict(
        label="2/6 — Cruise control engages",
        hold=6,
        speed=65, cc_state=1, set_speed=70, rpm=1800,
        telltales=None, nav=None, ev=None, hvac=None,
    ),
    dict(
        label="3/6 — Expanded tell-tale pack (VF-016/017/024/026/041/042; SW-BCM-005 publish, SW-IC-006 render)",
        hold=6,
        speed=65, cc_state=1, set_speed=70, rpm=1800,
        telltales=dict(ABSFault=1, ESCActive=1, TPMSFault=1, HSAActive=1, RearFog=1, FrontFog=1),
        nav=None, ev=None, hvac=None,
    ),
    dict(
        label="4/6 — Turn-by-turn nav upgrade (VF-064/065/067/068; SW-HU-004 publish, SW-IC-007 render)",
        hold=6,
        speed=65, cc_state=1, set_speed=70, rpm=1800,
        telltales=None,
        nav=dict(NavMode2=3, SpeedLimit=50, ETASeconds=180, NavDistance_m=350),
        ev=None, hvac=None,
    ),
    dict(
        label="5/6 — EV / battery status (VF-103/104/105; SW-CC-011 publish, SW-IC-008 render)",
        hold=6,
        speed=65, cc_state=1, set_speed=70, rpm=1800,
        telltales=None, nav=None,
        ev=dict(ERange_km=45, EVReady=0, RegenPower_kW=-12),
        hvac=None,
    ),
    dict(
        label="6/10 — HVAC/climate change + ambient temp (VF-130/131/132/133; SW-HU-005 publish, SW-IC-009 render)",
        hold=7,
        speed=95, cc_state=2, set_speed=100, rpm=3400,
        telltales=None, nav=None, ev=None,
        hvac=dict(HvacSetpoint_C=26, HvacFanSpeed=7, HvacAcOn=0, AmbientTemp_C=32),
        lane=None, warn=None, trip=None, safety=None,
    ),
    dict(
        label="7/10 — ADAS lane departure (VF-300/301/302/303; SW-BCM-009 publish, SW-IC-012 render)",
        hold=6,
        speed=90, cc_state=1, set_speed=100, rpm=2800,
        telltales=None, nav=None, ev=None, hvac=None,
        lane=dict(LDW_Left=1, LDW_Right=0, LKA_Active=1, LKA_Override=0,
                  LaneOffset_cm=92, LaneConf_pct=88),
        warn=None, trip=None, safety=None,
    ),
    dict(
        label="8/10 — Warnings round-robin (VF-320/321/322/323; SW-HU-008 publish, SW-IC-014 render)",
        hold=6,
        speed=90, cc_state=1, set_speed=100, rpm=2800,
        telltales=None, nav=None, ev=None, hvac=None, lane=None,
        warn=dict(WarnActive=1, WarnPriority=2, WarnCode=42,
                  WarnAckReq=0, WarnBlink=0, WarnCategory=1,
                  WarnCount=3, WarnIndex=0),
        trip=None, safety=None,
    ),
    dict(
        label="9/10 — Trip computer + maintenance alert (VF-330..333/340..342; SW-BCM-010 + SW-HU-007 publish, SW-IC-015/SW-IC-016 render)",
        hold=7,
        speed=85, cc_state=1, set_speed=90, rpm=2600,
        telltales=None, nav=None, ev=None, hvac=None, lane=None, warn=None,
        trip=dict(TripDist_m=42000, AvgSpeed_kph=85,
                  FuelEcon_dL100=7.2, TripTime_s=1764),
        maint=dict(ServiceDue_km=4800, OilLife_pct=62, NextSvcType=1),
        media=dict(MediaSource=0, MediaPlayState=1, MediaVolume=42, MediaTrackID=7),
        safety=None, vehicle_info=None,
    ),
    dict(
        label="10/10 — Safety pack + vehicle info (VF-350..353/360..361; SW-BCM-007 + SW-BCM-008 publish, SW-IC-017/SW-IC-018 render)",
        hold=7,
        speed=0, cc_state=0, set_speed=0, rpm=800,
        telltales=None, nav=None, ev=None, hvac=None, lane=None, warn=None,
        trip=None, maint=None, media=None,
        safety=dict(SeatbeltDriver=0, SeatbeltPass=1,
                    DoorFL=1, DoorFR=0, DoorRL=0, DoorRR=0,
                    TrunkOpen=0, AirbagFault=0),
        vehicle_info=dict(Odometer_km=42318, Heading_deg=247),
    ),
]


def run_step(db, bus, step: dict):
    print(f"  {step['label']}")
    if _uart_sock:
        uart_send_step(step)
        return
    send(db, bus, "VehicleSpeed", {"VehicleSpeed": step["speed"]})
    send_cc_command_raw(bus, step["cc_state"], step["set_speed"])
    # GearPos: 0=P when stopped, 1=D when moving (standard PRND sequencing)
    gear = 0 if step["speed"] == 0 else 1
    send(db, bus, "IC_Extended", {"EngineRPM": step["rpm"], "GearPos": gear, "TelltalesMask": 0})
    if step.get("telltales") is not None:
        send(db, bus, "TelltaleMask2", step["telltales"])
    if step.get("nav") is not None:
        send(db, bus, "NavExtended", step["nav"])
    if step.get("ev") is not None:
        send(db, bus, "EVStatus", step["ev"])
    if step.get("hvac") is not None:
        send(db, bus, "HVACStatus", step["hvac"])
    if step.get("lane") is not None:
        send(db, bus, "LaneStatus", step["lane"])
    if step.get("warn") is not None:
        send(db, bus, "WarningPack", step["warn"])
    if step.get("trip") is not None:
        send(db, bus, "TripData", step["trip"])
    if step.get("maint") is not None:
        send(db, bus, "MaintenanceStatus", step["maint"])
    if step.get("media") is not None:
        send(db, bus, "MediaStatus", step["media"])
    if step.get("safety") is not None:
        send(db, bus, "SafetyPack", step["safety"])
    if step.get("vehicle_info") is not None:
        send(db, bus, "VehicleInfo", step["vehicle_info"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="vcan0")
    ap.add_argument("--uart", default=None, metavar="SOCK",
                     help="UART socket path for SIL QEMU fallback (e.g. /tmp/cc_ic_uart.sock)")
    ap.add_argument("--hold-scale", type=float, default=1.0,
                     help="multiplier on each step's hold time (default 1.0)")
    args = ap.parse_args()

    if args.uart:
        print(f"  UART mode: connecting to {args.uart}")
        uart_connect(args.uart)
        db, bus = None, None
    else:
        db = cantools.database.load_file(DBC_PATH)
        bus = can.interface.Bus(channel=args.channel, interface="socketcan")

    try:
        if not _uart_sock:
            # Seed the two always-on HMI signals once up front (music/eco stay
            # on throughout; IC_HMI_Status doesn't carry theme anymore).
            send(db, bus, "IC_HMI_Status", {
                "DoorOpen": 0, "FuelLow": 0, "LeftTurn": 0, "RightTurn": 0, "HighBeam": 0,
                "MusicOn": 1, "EcoOn": 1, "NavMode": 15,
            })
        for step in STEPS:
            run_step(db, bus, step)
            time.sleep(step["hold"] * args.hold_scale)
        # Keep UART connection alive — re-send last state every 2s so the
        # display holds its final frame instead of reverting to defaults.
        if _uart_sock:
            print("  [holding last state — Ctrl-C to exit]")
            try:
                while True:
                    parts = []
                    for k in sorted(_uart_state.keys()):
                        v = _uart_state[k]
                        parts.append(f"{k}:{v:.2f}" if isinstance(v, float) else f"{k}:{v}")
                    _uart_sock.sendall((" ".join(parts) + "\n").encode())
                    time.sleep(2)
            except (KeyboardInterrupt, BrokenPipeError):
                pass
    finally:
        if _uart_sock:
            _uart_sock.close()
        elif bus:
            bus.shutdown()


if __name__ == "__main__":
    main()
