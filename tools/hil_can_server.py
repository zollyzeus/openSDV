#!/usr/bin/env python3
"""
hil_can_server.py — tiny HTTP→SocketCAN bridge for HIL manual testing.

Listens on port 9201. Accepts CORS requests from panel.html.
Translates signal-level POST requests into CAN frames on vcan0.

DBC (cruise_control.dbc) signal encoding:
  ID 200  VehicleSpeed  VehicleSpeed[0|16@1+](0.1,0)   raw = kph * 10
  ID 201  ActualSpeed   ActualSpeed[0|16@1+](0.1,0)    raw = kph * 10
  ID 500  CC_HMI        CC_HMI_Command[0|4], CC_HMI_SetSpeed[4|8]
  ID 560  IC_HMI_Status bit flags (door=0, fuel=1, left_turn=2, right_turn=3, high_beam=4)
  ID 561  IC_Extended   RPM[0|16], Gear[16|4], TTMask[20|11]
  ID 562  TelltalesMask2 extra telltales[0|6]
  ID 570  NavExtended   NavMode[0|4], SpeedLimit[4|8], ETASeconds[12|16]
  ID 580  EVStatus      ERange_km[0|12], EVReady[12|1], RegenPower_kW[13|7](1,-50)
  ID 590  HVACStatus    HvacSetpoint_C[0|8], HvacFanSpeed[8|4], HvacAcOn[12|1], AmbientTemp_C[16|8](1,-40)
"""

import argparse
import json
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

try:
    from tools.hvac_hub import HvacHub
except ImportError:                      # run as a script from tools/
    from hvac_hub import HvacHub

HUB = None   # HvacHub, created in main(); None = legacy panel-only behaviour

VCAN = "vcan0"
NETCFG = None            # opensdv.core.netconfig.NetConfig (set in main): who may write which frame
GATEWAY_BUSES = []       # extra buses that also receive HVAC gateway frames (e.g. the SIL bus)


def can_send(can_id: int, data: bytes, iface: str = None) -> None:
    dlc = min(len(data), 8)
    payload = data[:dlc].ljust(8, b"\x00")
    frame = struct.pack("=IB3x8s", can_id, dlc, payload)
    s = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    s.bind((iface or VCAN,))
    s.send(frame)
    s.close()


def speed_from_frame(can_id: int, data: bytes):
    """VehicleSpeed (ID 200) is uint16 little endian in 0.1 km/h; returns km/h, or None for any other frame."""
    return int.from_bytes(data[:2], "little") / 10.0 if can_id == 200 and len(data) >= 2 else None


def listen_vehicle_speed(iface: str, hub) -> None:
    """Keep hub.vehicle_kmh current from the bus, so cruise SET works whoever produces the speed (panel, simulation,
    a real ECU) and survives a hub restart. A speed POSTed to the panel server is also sent on the bus, so it arrives
    here as well. Several buses can carry a speed (panel on one, node simulation on another), so only a frame whose
    value differs from the previous frame on the same bus counts as a new reading: a bus that merely repeats its
    last value does not override one that just changed."""
    try:
        s = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        s.bind((iface,))
    except OSError:
        return                                             # that bus does not exist on this host
    last = None
    while True:
        frame = s.recv(16)
        can_id, dlc = struct.unpack("=IB", frame[:5])
        kmh = speed_from_frame(can_id & 0x1FFFFFFF, frame[8:8 + min(dlc, 8)])
        if kmh is not None and kmh != last:
            last = kmh
            hub.vehicle_kmh = kmh


def hvac_frame(state: dict) -> tuple:
    """HVACStatus (ID 590) from hub state: setpoint[0|8], fan[8|4], ac[12|1], ambient[16|8](-40)."""
    b01 = (state["temp"] & 0xFF) | ((state["fan"] & 0xF) << 8) | ((1 if state["ac"] else 0) << 12)
    return 590, struct.pack("<H", b01) + bytes([(state.get("ambient", 26) + 40) & 0xFF]) + b"\x00" * 5


def cc_command_frame(state: dict) -> tuple:
    """CC_Command (ID 100) per cruise_control.dbc: CCActive[0|1], CC_SetSpeed[1|8], CC_State[9|4]."""
    st = state["cc_state"] & 0xF
    raw = (1 if st else 0) | ((state["cc_set"] & 0xFF) << 1) | (st << 9)
    return 100, raw.to_bytes(4, "little") + bytes(4)


def cc_hmi_frame(cmd: int, speed: int) -> tuple:
    """CC_HMI (ID 500): command[0|4], set_speed[4|8]."""
    speed &= 0xFF
    return 500, bytes([(cmd & 0x0F) | ((speed & 0x0F) << 4), speed >> 4, 0, 0, 0, 0, 0, 0])


def send_cc(cmd, state: dict) -> None:
    """A head-unit button press: CC_HMI (what the HU would send) plus the CC ECU's resulting CC_Command.
    CruiseControl is simulated by the panel server in this stack, so it answers on the bus too."""
    frames = [cc_command_frame(state)]
    if cmd is not None:
        frames.insert(0, cc_hmi_frame(cmd, int(round(HUB.vehicle_kmh)) if HUB else 0))
    for cid, data in frames:
        if NETCFG is not None and NETCFG.writer(cid) not in ("gateway", "panel"):
            continue
        for bus in _gateway_buses():
            can_send(cid, data, bus)


def _gateway_buses():
    return [VCAN] + [b for b in GATEWAY_BUSES if b != VCAN]


def send_hvac(state: dict) -> None:
    cid, data = hvac_frame(state)
    # Gateway role: the real head unit (Ethernet) owns HVACStatus; forward it onto each bus once.
    if NETCFG is not None and NETCFG.writer(cid) not in ("gateway", "panel"):
        return
    for bus in _gateway_buses():
        can_send(cid, data, bus)


def encode_signals(body: dict) -> list[tuple[int, bytes]]:
    """Return list of (can_id, data) frames for the given signal dict."""
    frames = []

    # VehicleSpeed / ActualSpeed (ID 200, 201)
    if "speed" in body:
        raw = max(0, min(65535, int(round(float(body["speed"]) * 10.0))))
        payload = struct.pack("<H", raw) + b"\x00" * 6
        frames.append((200, payload))
        frames.append((201, payload))

    # CC_HMI (ID 500): command[0|4], set_speed[4|8]
    if "cc_command" in body or "cc_set_speed" in body:
        cmd = int(body.get("cc_command", 0)) & 0x0F
        spd = int(body.get("cc_set_speed", 0)) & 0xFF
        # SetSpeed occupies bits 4..11: low nibble in byte 0 bits 7:4, high nibble in byte 1 bits 3:0
        frames.append((500, bytes([cmd | ((spd & 0x0F) << 4), spd >> 4, 0, 0, 0, 0, 0, 0])))

    # IC_HMI_Status (ID 560): bit flags
    hmi_keys = ("door_open", "fuel_low", "left_turn", "right_turn", "high_beam", "music_on", "eco_on")
    if any(k in body for k in hmi_keys) or "nav_mode" in body:
        flags = 0
        for i, k in enumerate(hmi_keys):
            if body.get(k): flags |= (1 << i)
        nav = int(body.get("nav_mode", 0)) & 0xF
        frames.append((560, bytes([flags & 0xFF, nav, 0, 0, 0, 0, 0, 0])))

    # IC_Extended (ID 561): RPM[0|16], Gear[16|4], TTMask[20|11]
    if "rpm" in body or "gear" in body or "tt_mask" in body:
        rpm   = max(0, min(65535, int(body.get("rpm", 0))))
        gear  = max(0, min(15,    int(body.get("gear", 0))))
        ttm   = max(0, min(2047,  int(body.get("tt_mask", 0))))
        b0 = rpm & 0xFF
        b1 = (rpm >> 8) & 0xFF
        combined = (gear & 0xF) | ((ttm & 0x7FF) << 4)
        b2 = combined & 0xFF
        b3 = (combined >> 8) & 0xFF
        frames.append((561, bytes([b0, b1, b2, b3])))

    # TelltalesMask2 (ID 562)
    if "tt_mask2" in body:
        frames.append((562, bytes([int(body["tt_mask2"]) & 0x3F])))

    # NavExtended (ID 570)
    if "speed_limit" in body or "eta_s" in body:
        nav2  = int(body.get("nav_mode2", 0)) & 0xF
        limit = int(body.get("speed_limit", 0)) & 0xFF
        eta   = int(body.get("eta_s", 0)) & 0xFFFF
        # pack: NavMode[0|4] SpeedLimit[4|8] ETASeconds[12|16]
        word0 = nav2 | (limit << 4) | (eta << 12)
        payload = struct.pack("<I", word0) + b"\x00\x00\x00\x00"
        frames.append((570, payload))

    # EVStatus (ID 580): ERange_km[0|12], EVReady[12|1]
    if "ev_range_km" in body or "ev_ready" in body:
        rng  = max(0, min(4095, int(body.get("ev_range_km", 0))))
        rdy  = 1 if body.get("ev_ready") else 0
        word = rng | (rdy << 12)
        frames.append((580, struct.pack("<H", word) + b"\x00" * 6))

    # HVACStatus (ID 590)
    if "hvac_setpoint" in body or "hvac_fan" in body:
        setpt  = int(body.get("hvac_setpoint", 22)) & 0xFF
        fan    = int(body.get("hvac_fan", 0)) & 0xF
        ac     = 1 if body.get("hvac_ac_on") else 0
        ambraw = (int(body.get("ambient_temp", 26)) + 40) & 0xFF
        b01 = setpt | ((fan & 0xF) << 8) | (ac << 12)
        frames.append((590, struct.pack("<H", b01) + bytes([ambraw]) + b"\x00" * 5))

    return frames


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass  # silence request log

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) or b"{}"
            body = json.loads(raw)
            print(f"POST from {self.client_address[0]}:{self.client_address[1]} "
                  f"origin={self.headers.get('Origin')} ua={(self.headers.get('User-Agent') or '')[:40]} "
                  f"body={raw[:200]!r}", flush=True)
            if HUB is not None and "speed" in body:
                HUB.vehicle_kmh = float(body["speed"])
            hvac_keys = ("hvac_setpoint", "hvac_fan", "hvac_ac_on", "ambient_temp")
            hub_frames = []
            if HUB is not None and any(k in body for k in hvac_keys):
                # Climate goes through the hub: one shared state, published to head units,
                # and the CAN frame is built from that state (not from this request alone).
                HUB.set_from_panel(
                    temp=float(body["hvac_setpoint"]) if "hvac_setpoint" in body else None,
                    fan=int(body["hvac_fan"]) if "hvac_fan" in body else None,
                    ac=bool(body["hvac_ac_on"]) if "hvac_ac_on" in body else None,
                    ambient=body.get("ambient_temp"))
                hub_frames.append(hvac_frame(HUB.snapshot()))
                body = {k: v for k, v in body.items() if k not in hvac_keys}
            frames, blocked = [], []
            for can_id, data in encode_signals(body):
                w = NETCFG.writer(can_id) if NETCFG is not None else "panel"
                if w == "panel":
                    frames.append((can_id, data))
                else:      # owned by a real node or another simulation: never double-write
                    blocked.append({"id": f"{can_id:03X}", "owner": w})
            sent = []
            for can_id, data in frames:
                can_send(can_id, data)
                sent.append(f"{can_id:03X}#{data.hex().upper()}")
            for can_id, data in hub_frames:                  # HVAC gateway frame goes to every bus
                if NETCFG is None or NETCFG.writer(can_id) in ("gateway", "panel"):
                    for bus in _gateway_buses():
                        can_send(can_id, data, bus)
                    sent.append(f"{can_id:03X}#{data.hex().upper()}")
            out = {"ok": True, "frames": sent}
            if blocked:
                out["blocked"] = blocked
            resp = json.dumps(out).encode()
        except Exception as e:
            resp = json.dumps({"ok": False, "error": str(e)}).encode()

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(resp))
        self._cors()
        self.end_headers()
        self.wfile.write(resp)

    def do_GET(self):
        # health check + shared climate state (the panel polls this to follow head-unit changes)
        resp = json.dumps({"status": "ok", "iface": "vcan0",
                           "hvac": HUB.snapshot() if HUB is not None else None}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(resp))
        self._cors()
        self.end_headers()
        self.wfile.write(resp)


def lan_ip_towards(host: str):
    """Source IP the kernel would use to reach `host` (selects the LAN NIC for multicast)."""
    try:
        out = subprocess.run(["ip", "-4", "route", "get", host], capture_output=True, text=True).stdout
        return out.split("src")[1].split()[0]
    except Exception:
        return None


def main():
    global HUB
    ap = argparse.ArgumentParser(description="HTTP->SocketCAN bridge + shared HVAC hub")
    ap.add_argument("--board-ip", default="192.168.1.7", help="used to pick the LAN NIC for multicast")
    ap.add_argument("--sink", action="append", default=[], metavar="HOST:PORT",
                    help="extra unicast target for HVAC events (e.g. 127.0.0.1:30505 for the SIL "
                         "emulator head unit via `adb emu redir add udp:30505:30504`)")
    ap.add_argument("--no-hub", action="store_true", help="legacy behaviour: panel writes CAN only")
    ap.add_argument("--profile", default="hil", help="network_config.json profile (default hil)")
    ap.add_argument("--no-netconfig", action="store_true", help="disable single-writer enforcement")
    ap.add_argument("--gateway-bus", action="append", default=[],
                    help="extra bus that also receives gateway frames (HVAC), e.g. vcan1 for SIL")
    args = ap.parse_args()
    global NETCFG, VCAN, GATEWAY_BUSES
    GATEWAY_BUSES = list(args.gateway_bus)
    if not args.no_netconfig:
        try:
            from opensdv.core import netconfig
        except ImportError:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from opensdv.core import netconfig
        NETCFG = netconfig.load(args.profile)
        VCAN = NETCFG.bus
        netconfig.claim_bus(VCAN, args.profile, "panel")
        print(NETCFG.table(), flush=True)
    if not args.no_hub:
        sinks = [(h, int(p)) for h, p in (x.rsplit(":", 1) for x in args.sink)]
        HUB = HvacHub(on_change=send_hvac, on_cc=send_cc, iface_ip=lan_ip_towards(args.board_ip), sinks=sinks)
        HUB.start()
        # HVACStatus is cyclic on the bus (DBC GenMsgCycleTime 500 ms): late joiners get the state.
        def _cyclic():
            while True:
                time.sleep(0.5)
                try:
                    send_hvac(HUB.snapshot())
                    if HUB.cc["set"]:
                        send_cc(None, HUB.snapshot())        # CC_Command stays cyclic once cruise has been used
                except Exception:
                    pass
        threading.Thread(target=_cyclic, daemon=True).start()
        for bus in dict.fromkeys([VCAN, *GATEWAY_BUSES]):      # the HIL bus and any simulation bus (vcan1 in SIL)
            threading.Thread(target=listen_vehicle_speed, args=(bus, HUB), daemon=True).start()
        print(f"HVAC hub: multicast 239.0.0.1:30504 on {lan_ip_towards(args.board_ip)}, sinks={sinks}", flush=True)
    srv = HTTPServer(("127.0.0.1", 9201), Handler)
    print("HIL CAN server on http://127.0.0.1:9201", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
