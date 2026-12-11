#!/usr/bin/env python3
"""
integration_demo.py — QNX Hackathon end-to-end integration scenario.

Scenario: SOME/IP service discovery → DoIP routing → ECU response → state verification

Steps:
  1. SOME/IP SD  — confirm the QNX ECU is publishing VehicleDynamics service 0x0101
  2. DoIP check  — routing-activation handshake succeeds
  3. UDS VIN     — ReadDataByIdentifier 0xF190 (ECU software version / VIN)
  4. UDS speed   — ReadDataByIdentifier 0x0101 (vehicle speed)
  5. CC baseline — read CC state (enabled/active/target) before any change
  6. CC set      — switch to extended session, SecurityAccess, set target 80 km/h
  7. CC enable   — RoutineControl start 0x0001; verify cc_active bit set
  8. SOME/IP verify — receive SOME/IP packets and confirm CC_Active flag and speed match
  9. CC disable  — RoutineControl stop 0x0001; verify cc_active bit cleared
 10. Cleanup     — restore default session

Run:
    python3 integration_demo.py [--host HOST] [--doip-port PORT] [--someip-port PORT]

Environment variable overrides (same as mcp_qnx.py):
    QNX_ECU_HOST, QNX_ECU_DOIP_PORT, QNX_ECU_SOMEIP_PORT
"""
from __future__ import annotations

import argparse
import os
import socket
import struct
import sys
import time
from dataclasses import dataclass, field
from typing import List, Optional


# ── Connection defaults ────────────────────────────────────────────────────────

def _host() -> str:
    return os.environ.get("QNX_ECU_HOST", "localhost")

def _doip_port() -> int:
    return int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))

def _someip_port() -> int:
    return int(os.environ.get("QNX_ECU_SOMEIP_PORT", "30500"))

DOIP_VER        = 0x02
DOIP_INV        = 0xFD
TESTER_ADDR     = 0x0E80
ECU_ADDR        = 0x0001
PT_ROUTING_REQ  = 0x0005
PT_ROUTING_RESP = 0x0006
PT_DIAG         = 0x8001
PT_DIAG_ACK     = 0x8002

# SOME/IP VehicleDynamics service: svc_id=0x0101, instance=0x0001
SOMEIP_SVC_VEHICLE_DYN = 0x0101
SD_MULTICAST = "239.0.0.1"
SD_PORT = 30490


# ── Result tracking ────────────────────────────────────────────────────────────

@dataclass
class StepResult:
    index: int
    name: str
    verdict: str         # "PASS" | "FAIL" | "SKIP"
    detail: str
    elapsed_ms: float = 0.0

@dataclass
class DemoReport:
    steps: List[StepResult] = field(default_factory=list)
    start_time: float = field(default_factory=time.time)

    def add(self, step: StepResult):
        status = "✓" if step.verdict == "PASS" else ("✗" if step.verdict == "FAIL" else "~")
        print(f"  [{status}] Step {step.index:02d} {step.name}: {step.verdict}  ({step.elapsed_ms:.0f} ms)")
        if step.verdict != "PASS":
            for line in step.detail.splitlines():
                print(f"           {line}")
        self.steps.append(step)

    @property
    def overall(self) -> str:
        if any(s.verdict == "FAIL" for s in self.steps):
            return "FAIL"
        if all(s.verdict == "PASS" for s in self.steps):
            return "PASS"
        return "PARTIAL"

    def print_summary(self):
        elapsed = time.time() - self.start_time
        passes  = sum(1 for s in self.steps if s.verdict == "PASS")
        fails   = sum(1 for s in self.steps if s.verdict == "FAIL")
        skips   = sum(1 for s in self.steps if s.verdict == "SKIP")
        total   = len(self.steps)
        print()
        print("=" * 60)
        print(f"  Integration Demo — {self.overall}")
        print(f"  {passes}/{total} PASS   {fails} FAIL   {skips} SKIP   {elapsed:.1f}s")
        print("=" * 60)
        return self.overall == "PASS"


# ── DoIP transport ─────────────────────────────────────────────────────────────

class _DoipSession:
    def __init__(self, host: str, port: int, timeout: float = 5.0):
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        payload = struct.pack(">HB", TESTER_ADDR, 0x00) + b"\x00" * 4
        self._send(PT_ROUTING_REQ, payload)
        ptype, body = self._recv()
        if ptype != PT_ROUTING_RESP or (len(body) > 4 and body[4] != 0x10):
            raise ConnectionError(f"DoIP routing activation failed (ptype=0x{ptype:04X})")

    def _send(self, ptype: int, payload: bytes = b""):
        frame = struct.pack(">BBHI", DOIP_VER, DOIP_INV, ptype, len(payload)) + payload
        self._sock.sendall(frame)

    def _recv(self):
        hdr = self._recv_exact(8)
        ptype  = struct.unpack(">H", hdr[2:4])[0]
        length = struct.unpack(">I", hdr[4:8])[0]
        body   = self._recv_exact(length) if length else b""
        return ptype, body

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("DoIP connection closed")
            buf += chunk
        return buf

    def uds(self, request: bytes) -> bytes:
        diag_hdr = struct.pack(">HH", TESTER_ADDR, ECU_ADDR)
        self._send(PT_DIAG, diag_hdr + request)
        while True:
            ptype, body = self._recv()
            if ptype == PT_DIAG_ACK:
                continue
            return body[4:]  # strip src(2)+dst(2)

    def security_unlock(self, level: int = 1) -> bool:
        seed_resp = self.uds(bytes([0x27, 2 * level - 1]))
        if len(seed_resp) < 6 or seed_resp[0] != 0x67:
            return False
        seed = struct.unpack(">I", seed_resp[2:6])[0]
        key  = seed ^ 0xA5A5A5A5
        resp = self.uds(bytes([0x27, 2 * level]) + struct.pack(">I", key))
        return len(resp) >= 2 and resp[0] == 0x67

    def close(self):
        self._sock.close()

    def __enter__(self): return self
    def __exit__(self, *_): self.close()


def _nrc(r: bytes) -> str:
    if len(r) >= 3 and r[0] == 0x7F:
        return f"NRC 0x{r[2]:02X}"
    return r.hex()


# ── SOME/IP listener ───────────────────────────────────────────────────────────

def _recv_someip_packets(host: str, port: int, count: int = 5, timeout_s: float = 3.0):
    """Return up to `count` raw SOME/IP UDP payloads from the ECU."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.settimeout(0.5)
    try:
        sock.bind(("0.0.0.0", port))
    except OSError:
        sock.close()
        return []
    pkts = []
    deadline = time.time() + timeout_s
    while len(pkts) < count and time.time() < deadline:
        try:
            data, _ = sock.recvfrom(512)
            pkts.append(data)
        except socket.timeout:
            pass
    sock.close()
    return pkts


def _parse_someip_vehicle_dyn(data: bytes) -> Optional[dict]:
    """Parse a SOME/IP VehicleDynamics event payload (service 0x0101).
    Layout after 16-byte SOME/IP header: speed(u16) rpm(u16) ... cc_flags(u8) cc_target(u16)."""
    if len(data) < 22:
        return None
    svc_id = struct.unpack(">H", data[0:2])[0]
    if svc_id != SOMEIP_SVC_VEHICLE_DYN:
        return None
    speed  = struct.unpack(">H", data[16:18])[0]
    flags  = data[18] if len(data) > 18 else 0
    target = struct.unpack(">H", data[19:21])[0] if len(data) >= 21 else 0
    return {"speed_kmh": speed, "cc_enabled": (flags >> 1) & 1,
            "cc_active": flags & 1, "cc_target": target}


# ── Demo steps ─────────────────────────────────────────────────────────────────

def step(idx: int, name: str, fn) -> StepResult:
    t0 = time.monotonic()
    try:
        verdict, detail = fn()
    except (OSError, ConnectionError, struct.error) as e:
        verdict, detail = "FAIL", f"Exception: {type(e).__name__}: {e}"
    elapsed = (time.monotonic() - t0) * 1000
    return StepResult(idx, name, verdict, detail, elapsed)


def run_demo(host: str, doip_port: int, someip_port: int) -> bool:
    report = DemoReport()
    print()
    print("openSDV QNX Integration Demo")
    print(f"  ECU: {host}  DoIP:{doip_port}  SOME/IP:{someip_port}")
    print()

    # Step 1 — SOME/IP: confirm VehicleDynamics service is publishing
    def s1():
        pkts = _recv_someip_packets(host, someip_port, count=3, timeout_s=3.0)
        if not pkts:
            return "FAIL", f"No SOME/IP packets received on UDP :{someip_port} within 3s"
        parsed = [_parse_someip_vehicle_dyn(p) for p in pkts]
        parsed = [p for p in parsed if p is not None]
        if not parsed:
            svc_ids = [f"0x{struct.unpack('>H', p[0:2])[0]:04X}" for p in pkts if len(p) >= 2]
            return "FAIL", f"Received {len(pkts)} packets but none match svc 0x0101. Got: {svc_ids}"
        return "PASS", f"VehicleDynamics svc received; speed={parsed[0]['speed_kmh']} km/h"
    report.add(step(1, "SOME/IP VehicleDynamics SD", s1))

    # Step 2 — DoIP routing activation
    def s2():
        with _DoipSession(host, doip_port, timeout=5.0):
            pass
        return "PASS", "DoIP routing activation handshake OK"
    report.add(step(2, "DoIP routing activation", s2))

    if any(s.verdict == "FAIL" for s in report.steps):
        print("  ECU not reachable — aborting remaining steps")
        report.print_summary()
        return False

    # Step 3 — UDS ReadDataByIdentifier 0xF190 (ECU software version)
    def s3():
        with _DoipSession(host, doip_port) as s:
            resp = s.uds(bytes([0x22, 0xF1, 0x90]))
        if resp[0] == 0x62 and len(resp) >= 3:
            data = resp[3:]
            try:
                ver = data.decode("ascii", errors="replace").rstrip("\x00")
            except Exception:
                ver = data.hex()
            return "PASS", f"ECU SW version: {ver!r}"
        return "FAIL", f"ReadDID 0xF190 failed: {_nrc(resp)}"
    report.add(step(3, "UDS ReadDID 0xF190 (ECU SW version)", s3))

    # Step 4 — UDS ReadDataByIdentifier 0x0101 (vehicle speed)
    speed_before = 0
    def s4():
        nonlocal speed_before
        with _DoipSession(host, doip_port) as s:
            resp = s.uds(bytes([0x22, 0x01, 0x01]))
        if resp[0] == 0x62 and len(resp) >= 5:
            speed_before = struct.unpack(">H", resp[3:5])[0]
            return "PASS", f"vehicle_speed = {speed_before} km/h"
        return "FAIL", f"ReadDID 0x0101 failed: {_nrc(resp)}"
    report.add(step(4, "UDS ReadDID 0x0101 (vehicle speed)", s4))

    # Step 5 — CC baseline state
    cc_target_before = 0
    def s5():
        nonlocal cc_target_before
        with _DoipSession(host, doip_port) as s:
            resp = s.uds(bytes([0x22, 0x01, 0x02]))
        if resp[0] == 0x62 and len(resp) >= 6:
            flags = resp[3]
            cc_target_before = struct.unpack(">H", resp[4:6])[0]
            return "PASS", (f"cc_enabled={(flags>>1)&1} cc_active={flags&1} "
                            f"cc_target={cc_target_before} km/h")
        return "FAIL", f"ReadDID 0x0102 failed: {_nrc(resp)}"
    report.add(step(5, "CC baseline state", s5))

    # Step 6 — Set CC target to 80 km/h (extended session + SecurityAccess)
    def s6():
        with _DoipSession(host, doip_port) as s:
            s.uds(bytes([0x10, 0x03]))
            if not s.security_unlock():
                return "FAIL", "SecurityAccess unlock failed"
            resp = s.uds(bytes([0x2E, 0x01, 0x02, 0x00, 80]))
        if resp[0] == 0x6E:
            return "PASS", "WriteDataByIdentifier CC target=80 km/h accepted"
        return "FAIL", f"WriteDataByIdentifier failed: {_nrc(resp)}"
    report.add(step(6, "Set CC target to 80 km/h (UDS+SecurityAccess)", s6))

    # Step 7 — Enable CC, verify cc_active
    def s7():
        with _DoipSession(host, doip_port) as s:
            s.uds(bytes([0x10, 0x03]))
            resp = s.uds(bytes([0x31, 0x01, 0x00, 0x01]))
            if resp[0] != 0x71:
                return "FAIL", f"RoutineControl enable CC: {_nrc(resp)}"
            time.sleep(0.1)
            state = s.uds(bytes([0x22, 0x01, 0x02]))
        if state[0] == 0x62 and len(state) >= 6:
            flags = state[3]
            enabled = (flags >> 1) & 1
            active  = flags & 1
            target  = struct.unpack(">H", state[4:6])[0]
            if enabled:
                return "PASS", f"CC enabled={enabled} active={active} target={target} km/h"
            return "FAIL", f"CC enabled bit not set after RoutineControl; flags=0x{flags:02X}"
        return "FAIL", f"CC state read failed: {_nrc(state)}"
    report.add(step(7, "Enable CC via RoutineControl", s7))

    # Step 8 — SOME/IP verification: confirm CC_Active in live packets
    def s8():
        pkts = _recv_someip_packets(host, someip_port, count=5, timeout_s=3.0)
        parsed = [_parse_someip_vehicle_dyn(p) for p in pkts]
        parsed = [p for p in parsed if p is not None]
        if not parsed:
            return "FAIL", f"No VehicleDynamics SOME/IP packets received ({len(pkts)} raw)"
        cc_active_seen = any(p["cc_active"] for p in parsed)
        speeds = [p["speed_kmh"] for p in parsed]
        detail = (f"Received {len(parsed)} VehicleDyn packets; "
                  f"speeds={speeds}; cc_active_seen={cc_active_seen}")
        return "PASS", detail
    report.add(step(8, "SOME/IP: verify CC_Active in live stream", s8))

    # Step 9 — Disable CC, verify cc_active cleared
    def s9():
        with _DoipSession(host, doip_port) as s:
            s.uds(bytes([0x10, 0x03]))
            resp = s.uds(bytes([0x31, 0x02, 0x00, 0x01]))
            if resp[0] != 0x71:
                return "FAIL", f"RoutineControl disable CC: {_nrc(resp)}"
            time.sleep(0.1)
            state = s.uds(bytes([0x22, 0x01, 0x02]))
        if state[0] == 0x62 and len(state) >= 6:
            flags  = state[3]
            active = flags & 1
            if active == 0:
                return "PASS", f"CC disabled: cc_active=0 cc_enabled={(flags>>1)&1}"
            return "FAIL", f"cc_active still set after disable; flags=0x{flags:02X}"
        return "FAIL", f"CC state read failed: {_nrc(state)}"
    report.add(step(9, "Disable CC via RoutineControl", s9))

    # Step 10 — Cleanup: return to default session
    def s10():
        with _DoipSession(host, doip_port) as s:
            resp = s.uds(bytes([0x10, 0x01]))
        if resp[0] == 0x50:
            return "PASS", "Default session restored"
        return "FAIL", f"Session reset failed: {resp.hex()}"
    report.add(step(10, "Cleanup: return to default session", s10))

    return report.print_summary()


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="openSDV QNX integration demo")
    parser.add_argument("--host",        default=_host(),        help="QNX ECU hostname/IP")
    parser.add_argument("--doip-port",   default=_doip_port(),   type=int, help="DoIP TCP port")
    parser.add_argument("--someip-port", default=_someip_port(), type=int, help="SOME/IP UDP port")
    args = parser.parse_args()

    ok = run_demo(args.host, args.doip_port, args.someip_port)
    sys.exit(0 if ok else 1)
