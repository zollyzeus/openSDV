#!/usr/bin/env python3
"""
lin_body_sim.py — LIN bus simulation for Body signals  ≡ CANoe .LIN + LDF

Simulates a LIN 2.1 cluster with:
  Master:  BodyControl (Python)
  Slaves:  WindowControl, AmbientLight, SeatControl

LIN Schedule Table "NormalTable" (20ms cycle):
  frame 0x01  WindowStatus    (0x20 WindowControl)   8 bytes
  frame 0x02  AmbientLight    (0x21 AmbientLight)     4 bytes
  frame 0x03  SeatPosition    (0x22 SeatControl)      4 bytes
  frame 0x10  CC_LIN_Status   (0x00 Master/BC)        2 bytes  — CC state from ECU
  frame 0x11  BodyDiag        (0x00 Master/BC)        1 byte   — DTC summary flag

Signals forwarded to KUKSA / UART via shared state:
  window_pos (0-100 %)
  ambient_r, ambient_g, ambient_b (0-255)
  seat_recline (0-90 deg)
  cc_lin_state (mirrors EcuState.cc_state)

Runs in-process (no hardware), using a simple TCP socket on port 19100 to expose
the LIN schedule as a stream of decoded frames (for the Protocol Monitor tab in
opensdv_workbench.py).

Usage:
  python3 lin_body_sim.py [--port 19100] [--cycle-ms 20]
"""
import argparse
import json
import math
import random
import socket
import struct
import threading
import time

# ── LIN frame definitions (from conceptual LDF) ──────────────────────────────
LIN_FRAMES = {
    0x01: {"name": "WindowStatus",   "publisher": "WindowControl",  "length": 8,
           "signals": {"window_pos": (0, 7), "window_fl": (8, 7), "window_fr": (16, 7), "window_rl": (24, 7)}},
    0x02: {"name": "AmbientLight",   "publisher": "AmbientLight",   "length": 4,
           "signals": {"ambient_r": (0, 8), "ambient_g": (8, 8), "ambient_b": (16, 8), "ambient_en": (24, 1)}},
    0x03: {"name": "SeatPosition",   "publisher": "SeatControl",    "length": 4,
           "signals": {"seat_recline": (0, 7), "seat_slide": (7, 7), "lumbar": (14, 4), "heat": (18, 2)}},
    0x10: {"name": "CC_LIN_Status",  "publisher": "BodyControl",    "length": 2,
           "signals": {"cc_state": (0, 4), "cc_speed": (4, 8)}},
    0x11: {"name": "BodyDiag",       "publisher": "BodyControl",    "length": 1,
           "signals": {"dtc_pending": (0, 1), "dtc_count": (1, 4)}},
}

# LIN 2.1 enhanced checksum calculation
def _lin_checksum(frame_id: int, data: bytes, enhanced: bool = True) -> int:
    total = sum(data)
    if enhanced:
        total += frame_id & 0x3F
    while total > 0xFF:
        total = (total & 0xFF) + (total >> 8)
    return (~total) & 0xFF

def _protected_id(frame_id: int) -> int:
    """Compute LIN 2.1 protected identifier from 6-bit frame ID."""
    p0 = ((frame_id >> 0) ^ (frame_id >> 1) ^ (frame_id >> 2) ^ (frame_id >> 4)) & 1
    p1 = (~((frame_id >> 1) ^ (frame_id >> 3) ^ (frame_id >> 4) ^ (frame_id >> 5))) & 1
    return (frame_id & 0x3F) | (p0 << 6) | (p1 << 7)


class LinBusSim:
    def __init__(self, port: int = 19100, cycle_ms: int = 20):
        self._port = port
        self._cycle_ms = cycle_ms
        self._running = False
        self._clients = []
        self._clients_lock = threading.Lock()

        # Slave signal state (slow-drifting simulation)
        self._state = {
            "window_pos": 100, "window_fl": 100, "window_fr": 100,
            "window_rl": 100, "ambient_r": 0, "ambient_g": 180, "ambient_b": 255,
            "ambient_en": 1, "seat_recline": 20, "seat_slide": 50,
            "lumbar": 4, "heat": 0, "cc_state": 0, "cc_speed": 0,
            "dtc_pending": 0, "dtc_count": 0,
        }
        self._tick = 0

    def start(self):
        self._running = True
        threading.Thread(target=self._accept_loop, daemon=True, name="lin-accept").start()
        threading.Thread(target=self._schedule_loop, daemon=True, name="lin-sched").start()

    def stop(self):
        self._running = False

    # ── TCP server: stream decoded frames to any listener ────────────────────
    def _accept_loop(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", self._port))
        srv.listen(8)
        srv.settimeout(0.5)
        while self._running:
            try:
                conn, addr = srv.accept()
                with self._clients_lock:
                    self._clients.append(conn)
            except socket.timeout:
                pass

    def _broadcast(self, msg: dict):
        line = json.dumps(msg) + "\n"
        dead = []
        with self._clients_lock:
            for c in self._clients:
                try:
                    c.sendall(line.encode())
                except Exception:
                    dead.append(c)
            for c in dead:
                self._clients.remove(c)

    # ── LIN schedule loop ─────────────────────────────────────────────────────
    def _schedule_loop(self):
        """NormalTable: transmit each frame in round-robin order."""
        frame_ids = [0x01, 0x02, 0x03, 0x10, 0x11]
        fi = 0
        while self._running:
            self._tick += 1
            self._simulate_slaves()

            fid = frame_ids[fi % len(frame_ids)]
            fi += 1
            frame_def = LIN_FRAMES[fid]
            data = self._encode_frame(fid)
            pid = _protected_id(fid)
            checksum = _lin_checksum(pid, data)

            # Broadcast decoded frame to listeners
            decoded = {
                "protocol":  "LIN",
                "timestamp": datetime_ms(),
                "frame_id":  f"0x{fid:02X}",
                "pid":       f"0x{pid:02X}",
                "name":      frame_def["name"],
                "publisher": frame_def["publisher"],
                "data":      data.hex().upper(),
                "checksum":  f"0x{checksum:02X}",
                "signals":   {k: self._state[k] for k in frame_def["signals"] if k in self._state},
            }
            self._broadcast(decoded)

            time.sleep(self._cycle_ms / 1000.0)

    def _simulate_slaves(self):
        """Slowly drift slave signals for simulation realism."""
        t = self._tick
        s = self._state
        # Ambient light cycles through hue
        angle = (t * 0.5) % 360
        import colorsys
        r, g, b = colorsys.hsv_to_rgb(angle / 360.0, 0.8, 1.0)
        s["ambient_r"] = int(r * 255)
        s["ambient_g"] = int(g * 255)
        s["ambient_b"] = int(b * 255)
        # Window: slowly opens/closes
        if t % 500 < 250:
            s["window_pos"] = min(100, s["window_pos"] + 1)
        else:
            s["window_pos"] = max(0, s["window_pos"] - 1)
        # Seat: gentle recline
        s["seat_recline"] = int(20 + 10 * math.sin(t * 0.02))

    def _encode_frame(self, fid: int) -> bytes:
        frame_def = LIN_FRAMES[fid]
        data = bytearray(frame_def["length"])
        for sig_name, (bit_start, bit_len) in frame_def["signals"].items():
            val = self._state.get(sig_name, 0)
            byte_pos = bit_start // 8
            bit_off  = bit_start % 8
            mask = (1 << bit_len) - 1
            val_masked = int(val) & mask
            # Pack little-endian into data bytes
            packed = val_masked << bit_off
            for i in range(frame_def["length"]):
                byte = (packed >> (8 * i)) & 0xFF
                if byte:
                    data[byte_pos + i] |= byte
        return bytes(data)

    def set_signal(self, name: str, value):
        if name in self._state:
            self._state[name] = value


def datetime_ms() -> str:
    return time.strftime("%H:%M:%S.") + f"{int((time.time() % 1) * 1000):03d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port",     type=int, default=19100)
    ap.add_argument("--cycle-ms", type=int, default=20)
    args = ap.parse_args()

    sim = LinBusSim(port=args.port, cycle_ms=args.cycle_ms)
    sim.start()
    print(f"LIN body sim running on TCP:{args.port}  (20ms NormalTable schedule)")
    print("Signals: window_pos, ambient_r/g/b, seat_recline, cc_state, dtc_pending")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        sim.stop()


if __name__ == "__main__":
    main()
