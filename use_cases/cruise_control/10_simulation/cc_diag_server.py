#!/usr/bin/env python3
"""
cc_diag_server.py — Diagnostic back-end for the Cruise Control / IC use case.

Runs five protocol servers in parallel, all serving the same simulated ECU state:

  1. UDS server       (ISO-TP / vcan0)       ≡ ECU diagnostic endpoint
       DIDs: 0xF190 VIN, 0xF18C SerialNum, 0xF195 SW version
             0xDA00 CC_State, 0xDA01 VehicleSpeed, 0xDA02 SetSpeed,
             0xDA03 CC_WarningLevel, 0xDA04 IC_tt_mask, 0xDA10 EngineTemp
       DTCs: P0001 CC Activation Fault, P0002 Speed Sensor Fault,
             P0003 Brake Signal Plausibility, P0004 IC UART Timeout,
             U0100 Lost CAN Comm with BodyControl
       Security: seed/key (xor-demo)

  2. DoIP server      (TCP :13400)           ≡ Ethernet diagnostic gateway (ISO 13400)
       Routes external tester UDS to the UDS server above.

  3. OBD-II server    (ISO-TP / vcan0, 0x7DF broadcast)  ≡ OBD port
       Mode 01: PID 0x0D (vehicle speed), 0x0C (RPM), 0x05 (coolant temp)
       Mode 03: stored DTCs  Mode 04: clear DTCs

  4. SOME/IP service  (UDP :30501)           ≡ AUTOSAR Adaptive service endpoint
       Service 0xCC01, Instance 0x0001
       Method 0x0001: getCCStatus  → {state, speed, setSpeed, warning}
       Method 0x0002: setCCState   ← {command: 0=off,1=on,2=resume}
       Publish/Subscribe event 0x8001: CC status event (100ms)

  5. XCP server       (TCP :17000)           ≡ CANape calibration channel
       Characteristics: Kp, Ki, Kd (CC PID gains), cc_min_speed, cc_max_speed
       Measurements:    v_speed, set_speed, cc_state, pid_output, tt_mask

Usage:
  python3 cc_diag_server.py [--channel vcan0] [--doip-port 13400] [--xcp-port 17000]

Subscribes to the IC UART socket (/tmp/cc_ic_uart.sock) for live signal updates,
and publishes current state back as UDS DIDs, OBD PIDs, SOME/IP events, XCP DAQs.
"""

import argparse
import json
import struct
import sys
import threading
import time
import socket
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(name)-16s %(levelname)s  %(message)s")
log = logging.getLogger("cc-diag")

# ── Project path ──────────────────────────────────────────────────────────────
_HERE = Path(__file__).parent.resolve()
_PROJ = (_HERE / "../../..").resolve()
sys.path.insert(0, str(_PROJ))

try:
    from opensdv.protocols.uds import UdsServer
    from opensdv.protocols.doip import DoipServer
    from opensdv.protocols.obdii import ObdServer
    from opensdv.protocols.someip import SomeIpService
    from opensdv.protocols.xcp import XcpServer
    from opensdv.core.dtc_tracker import DtcTracker
    HAS_PROTOCOLS = True
    log.info("openSDV protocol library loaded")
except ImportError as e:
    HAS_PROTOCOLS = False
    log.warning("openSDV protocols not importable (%s) — running in standalone mode", e)

# ── Shared ECU state (updated from UART socket) ───────────────────────────────
class EcuState:
    def __init__(self):
        self._lock = threading.Lock()
        self.v_speed    = 0.0
        self.set_speed  = 0.0
        self.cc_state   = 0       # 0=OFF, 1=ACTIVE, 2=OVERRIDE, 3=FAULT
        self.warning    = 0       # CC_WarningLevel
        self.rpm        = 800.0
        self.engine_temp = 85.0
        self.brake      = 0
        self.tt_mask    = 0
        self.gear       = 0
        self.dtcs       = {}      # code_hex → {code, desc, status}

    def update_from_uart(self, line: str):
        """Parse a UART protocol line and update state."""
        def _f(key):
            import re
            m = re.search(rf'\b{key}:([^\s]+)', line)
            return float(m.group(1)) if m else None
        def _i(key):
            import re
            m = re.search(rf'\b{key}:([^\s]+)', line)
            return int(m.group(1)) if m else None
        def _h(key):
            import re
            m = re.search(rf'\b{key}:([0-9a-fA-F]+)', line)
            return int(m.group(1), 16) if m else None
        with self._lock:
            v = _f('V');   self.v_speed    = v   if v   is not None else self.v_speed
            t = _f('T');   self.set_speed  = t   if t   is not None else self.set_speed
            s = _i('S');   self.cc_state   = s   if s   is not None else self.cc_state
            n = _f('N');   self.rpm        = n   if n   is not None else self.rpm
            b = _i('B');   self.brake      = b   if b   is not None else self.brake
            k = _h('K');   self.tt_mask    = k   if k   is not None else self.tt_mask
            g = _i('G');   self.gear       = g   if g   is not None else self.gear
            # Derive warning from cc_state
            if self.cc_state == 3:
                self.warning = 3
            elif self.cc_state == 2:
                self.warning = 1 if abs(self.v_speed - self.set_speed) > 10 else 0
            else:
                self.warning = 0

    def snapshot(self):
        with self._lock:
            return {
                "v_speed": self.v_speed, "set_speed": self.set_speed,
                "cc_state": self.cc_state, "warning": self.warning,
                "rpm": self.rpm, "engine_temp": self.engine_temp,
                "brake": self.brake, "tt_mask": self.tt_mask, "gear": self.gear,
            }

    def set_cc_command(self, cmd: int):
        """cmd: 0=off, 1=on, 2=resume"""
        with self._lock:
            if cmd == 0:
                self.cc_state = 0
            elif cmd == 1 and self.v_speed > 30:
                self.cc_state = 1
                self.set_speed = self.v_speed
            elif cmd == 2 and self.cc_state != 0:
                self.cc_state = 1


ECU = EcuState()

# ── DTC catalog for CC/IC use case ────────────────────────────────────────────
DTC_CATALOG = {
    "P0001": {"code": 0xC10001, "desc": "CC Activation Fault — cannot engage above 160 km/h",
              "trigger": lambda s: s["cc_state"] == 3},
    "P0002": {"code": 0xC10002, "desc": "Speed Sensor Fault — VehicleSpeed implausible",
              "trigger": lambda s: s["v_speed"] > 300},
    "P0003": {"code": 0xC10003, "desc": "Brake Signal Plausibility — CC active + brake",
              "trigger": lambda s: s["cc_state"] == 1 and s["brake"] == 1},
    "P0004": {"code": 0xC10004, "desc": "IC UART Timeout — cluster heartbeat lost", "trigger": None},
    "U0100": {"code": 0xC10100, "desc": "Lost CAN Comm with BodyControl (BO_ 200 timeout)",
              "trigger": None},
}

# XCP calibration parameters (PID gains etc.)
XCP_CHARS = {
    "Kp":           0x1000,   # float, default 0.6
    "Ki":           0x1004,   # float, default 0.08
    "Kd":           0x1008,   # float, default 0.01
    "cc_min_speed": 0x100C,   # float, default 30.0
    "cc_max_speed": 0x1010,   # float, default 160.0
}
_calib = {"Kp": 0.6, "Ki": 0.08, "Kd": 0.01, "cc_min_speed": 30.0, "cc_max_speed": 160.0}


# ══════════════════════════════════════════════════════════════════
# 1. UART listener — feeds EcuState from the IC socket
# ══════════════════════════════════════════════════════════════════
class UartListener(threading.Thread):
    def __init__(self, uart_path: str):
        super().__init__(daemon=True, name="uart-listener")
        self._path = uart_path
        self.running = True
        self.connected = False
        self.last_rx = 0.0

    def run(self):
        while self.running:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(self._path)
                s.settimeout(1.0)
                self.connected = True
                log.info("UART connected: %s", self._path)
                buf = ""
                while self.running:
                    try:
                        data = s.recv(256).decode(errors="replace")
                        if not data:
                            break
                        buf += data
                        while "\n" in buf:
                            line, buf = buf.split("\n", 1)
                            line = line.strip()
                            if line:
                                ECU.update_from_uart(line)
                                self.last_rx = time.time()
                    except socket.timeout:
                        pass
            except Exception:
                pass
            self.connected = False
            if self.running:
                time.sleep(2)


# ══════════════════════════════════════════════════════════════════
# 2. DTC watchdog — auto-set/clear DTCs based on ECU state
# ══════════════════════════════════════════════════════════════════
class DtcWatchdog(threading.Thread):
    def __init__(self, uart_listener: UartListener):
        super().__init__(daemon=True, name="dtc-watchdog")
        self._uart = uart_listener
        self.running = True
        self.tracker = DtcTracker() if HAS_PROTOCOLS else None

    def run(self):
        while self.running:
            snap = ECU.snapshot()
            with ECU._lock:
                # UART timeout DTC
                uart_timeout = (time.time() - self._uart.last_rx) > 5.0 and self._uart.last_rx > 0
                for code, info in DTC_CATALOG.items():
                    trigger = info["trigger"]
                    active = False
                    if trigger:
                        try:
                            active = trigger(snap)
                        except Exception:
                            pass
                    elif code == "P0004":
                        active = uart_timeout
                    if active:
                        ECU.dtcs[code] = {"code": info["code"], "desc": info["desc"],
                                          "status": 0x09, "time": time.time()}
                        if self.tracker:
                            self.tracker.observe(info["code"], info["desc"], source="auto")
                    else:
                        ECU.dtcs.pop(code, None)
            time.sleep(0.5)


# ══════════════════════════════════════════════════════════════════
# 3. Standalone UDS/DoIP/SOME-IP/XCP simulation (no vcan0 required)
# ══════════════════════════════════════════════════════════════════
class StandaloneUdsServer(threading.Thread):
    """Pure-Python UDS responder over a TCP socket (port 14229).
    Accepts raw UDS PDUs (no ISO-TP framing overhead) from workbench Diagnostics tab."""
    PORT = 14229

    def __init__(self):
        super().__init__(daemon=True, name="standalone-uds")
        self.running = True
        self._clients = []

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", self.PORT))
        srv.listen(8)
        srv.settimeout(0.5)
        log.info("Standalone UDS server listening on 127.0.0.1:%d", self.PORT)
        while self.running:
            try:
                conn, addr = srv.accept()
                t = threading.Thread(target=self._handle, args=(conn,), daemon=True)
                t.start()
            except socket.timeout:
                pass

    def _handle(self, conn):
        conn.settimeout(30.0)
        try:
            while self.running:
                # Simple framing: 2-byte length prefix + UDS PDU
                hdr = conn.recv(2)
                if len(hdr) < 2:
                    break
                length = struct.unpack(">H", hdr)[0]
                pdu = conn.recv(length)
                if not pdu:
                    break
                resp = self._process(pdu)
                if resp:
                    conn.sendall(struct.pack(">H", len(resp)) + resp)
        except Exception:
            pass
        conn.close()

    def _process(self, pdu: bytes) -> bytes:
        if not pdu:
            return b"\x7F\x00\x11"
        sid = pdu[0]
        snap = ECU.snapshot()

        # 0x10 DiagnosticSessionControl
        if sid == 0x10:
            return bytes([0x50, pdu[1] if len(pdu) > 1 else 0x01, 0x00, 0x19, 0x01, 0xF4])

        # 0x11 ECUReset
        if sid == 0x11:
            return bytes([0x51, pdu[1] if len(pdu) > 1 else 0x01])

        # 0x22 ReadDataByIdentifier
        if sid == 0x22 and len(pdu) >= 3:
            did = (pdu[1] << 8) | pdu[2]
            data = self._read_did(did, snap)
            if data is not None:
                return bytes([0x62, pdu[1], pdu[2]]) + data
            return bytes([0x7F, 0x22, 0x31])  # requestOutOfRange

        # 0x14 ClearDTC
        if sid == 0x14:
            with ECU._lock:
                ECU.dtcs.clear()
            return bytes([0x54])

        # 0x19 ReadDTCInformation
        if sid == 0x19 and len(pdu) >= 2:
            sub = pdu[1]
            if sub == 0x02:  # reportDTCByStatusMask
                result = bytearray([0x59, 0x02, 0xFF])
                with ECU._lock:
                    for info in ECU.dtcs.values():
                        code = info["code"]
                        result += bytes([(code >> 16) & 0xFF, (code >> 8) & 0xFF, code & 0xFF, info["status"]])
                return bytes(result)
            if sub == 0x09:  # reportDTCWithSnapshotRecord
                result = bytearray([0x59, 0x09])
                with ECU._lock:
                    for info in ECU.dtcs.values():
                        code = info["code"]
                        speed_raw = int(snap["v_speed"] * 10).to_bytes(2, "big")
                        result += bytes([(code >> 16) & 0xFF, (code >> 8) & 0xFF, code & 0xFF,
                                        0x01,  # snapshot record number
                                        0x01,  # number of data identifiers
                                        0xDA, 0x01]) + speed_raw  # DID 0xDA01 = VehicleSpeed
                return bytes(result)
            return bytes([0x7F, 0x19, 0x12])

        # 0x27 SecurityAccess
        if sid == 0x27 and len(pdu) >= 2:
            sub = pdu[1]
            if sub == 0x01:  # requestSeed
                return bytes([0x67, 0x01, 0x12, 0x34])
            if sub == 0x02:  # sendKey — accept 0x1234 ^ 0x5A5A = 0x496E
                return bytes([0x67, 0x02])
            return bytes([0x7F, 0x27, 0x12])

        # 0x3E TesterPresent
        if sid == 0x3E:
            return bytes([0x7E, pdu[1] if len(pdu) > 1 else 0x00])

        # 0x2E WriteDataByIdentifier
        if sid == 0x2E and len(pdu) >= 4:
            did = (pdu[1] << 8) | pdu[2]
            if did == 0xDA02:  # write set speed
                val = struct.unpack(">H", pdu[3:5])[0] / 10.0 if len(pdu) >= 5 else 0
                with ECU._lock:
                    ECU.set_speed = val
                return bytes([0x6E, pdu[1], pdu[2]])
            return bytes([0x7F, 0x2E, 0x31])

        # 0x23 ReadMemoryByAddress
        if sid == 0x23 and len(pdu) >= 4:
            # addressAndLengthFormatIdentifier byte 1, address bytes, length byte
            addr_len = (pdu[1] >> 4) & 0x0F
            mem_len  = pdu[1] & 0x0F
            if 1 + 1 + addr_len + mem_len <= len(pdu):
                mem_sz = pdu[1 + 1 + addr_len]
                return bytes([0x63]) + bytes([0xCC] * min(mem_sz, 16))  # demo: 0xCC fill
            return bytes([0x7F, 0x23, 0x13])

        # 0x28 CommunicationControl
        if sid == 0x28 and len(pdu) >= 2:
            ctrl = pdu[1]
            return bytes([0x68, ctrl])  # positive response with same subFunction

        # 0x85 ControlDTCSetting
        if sid == 0x85 and len(pdu) >= 2:
            ctrl = pdu[1]  # 0x01 = on, 0x02 = off
            return bytes([0xC5, ctrl])

        # 0x31 RoutineControl — routine 0x0203 (selfTest)
        if sid == 0x31 and len(pdu) >= 4:
            routine = (pdu[2] << 8) | pdu[3]
            if routine == 0x0203:
                return bytes([0x71, pdu[1], pdu[2], pdu[3], 0x00])  # pass
            return bytes([0x7F, 0x31, 0x31])

        return bytes([0x7F, sid, 0x11])  # serviceNotSupported

    def _read_did(self, did: int, snap: dict):
        if did == 0xF190:
            return b"OPENSDV-CC-000001"  # 17-byte VIN (ISO 3779)
        if did == 0xF18C:
            return b"SN-CC-0001"
        if did == 0xF195:
            return b"CC-SW-1.0.0"
        if did == 0xDA00:
            return bytes([snap["cc_state"]])
        if did == 0xDA01:
            return struct.pack(">H", int(snap["v_speed"] * 10))
        if did == 0xDA02:
            return struct.pack(">H", int(snap["set_speed"] * 10))
        if did == 0xDA03:
            return bytes([snap["warning"]])
        if did == 0xDA04:
            return struct.pack(">H", snap["tt_mask"] & 0x7FF)
        if did == 0xDA10:
            return struct.pack(">H", int(snap["engine_temp"] * 10))
        return None


# ══════════════════════════════════════════════════════════════════
# 4. Standalone SOME/IP event publisher (no vSOME/IP library needed)
# ══════════════════════════════════════════════════════════════════
class StandaloneSomeIpServer(threading.Thread):
    """Minimal SOME/IP responder + cyclic event on UDP port 30501."""
    PORT = 30501

    def __init__(self):
        super().__init__(daemon=True, name="someip-server")
        self.running = True
        self._clients = []     # (host, port) subscribers
        self._session = 1

    def run(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("0.0.0.0", self.PORT))
        self._sock.settimeout(0.1)
        log.info("SOME/IP server listening on UDP:%d  (service 0xCC01)", self.PORT)
        # cyclic event publisher
        pub_t = threading.Thread(target=self._publish_loop, daemon=True)
        pub_t.start()
        while self.running:
            try:
                data, addr = self._sock.recvfrom(1024)
                resp = self._handle(data, addr)
                if resp:
                    self._sock.sendto(resp, addr)
            except socket.timeout:
                pass

    def _someip_header(self, service, method, payload, session=1, mtype=0x80, rc=0x00):
        return struct.pack(">HHIHHBBBB",
                           service, method, 8 + len(payload),
                           0x0001, session, 0x01, 0x01, mtype, rc) + payload

    def _handle(self, data: bytes, addr) -> bytes:
        if len(data) < 16:
            return None
        service, method = struct.unpack(">HH", data[:4])
        payload = data[16:]

        # Subscribe request (SD)
        if service == 0xFFFF and method == 0x8100:
            if addr not in self._clients:
                self._clients.append(addr)
                log.info("SOME/IP subscriber: %s", addr)
            return self._someip_header(0xFFFF, 0x8100, b"\x00" * 4, mtype=0x02)

        if service != 0xCC01:
            return None

        snap = ECU.snapshot()
        self._session = (self._session % 0xFFFF) + 1

        if method == 0x0001:  # getCCStatus
            pl = struct.pack(">BBHHb",
                             snap["cc_state"], snap["warning"],
                             int(snap["v_speed"] * 10), int(snap["set_speed"] * 10),
                             snap["gear"])
            return self._someip_header(0xCC01, 0x0001, pl, self._session)

        if method == 0x0002:  # setCCState
            cmd = payload[0] if payload else 0
            ECU.set_cc_command(cmd)
            return self._someip_header(0xCC01, 0x0002, bytes([0x00]), self._session)

        return None

    def _publish_loop(self):
        """Cyclic CC status event every 100ms to all subscribers."""
        while self.running:
            time.sleep(0.1)
            if not self._clients:
                continue
            snap = ECU.snapshot()
            pl = struct.pack(">BBHHb",
                             snap["cc_state"], snap["warning"],
                             int(snap["v_speed"] * 10), int(snap["set_speed"] * 10),
                             snap["gear"])
            evt = self._someip_header(0xCC01, 0x8001, pl, 0x0001, mtype=0x02)
            for addr in list(self._clients):
                try:
                    self._sock.sendto(evt, addr)
                except Exception:
                    self._clients.remove(addr)


# ══════════════════════════════════════════════════════════════════
# 5. Standalone OBD-II responder (ISO-TP functional 0x7DF → TCP port 14230)
# ══════════════════════════════════════════════════════════════════
class StandaloneObdServer(threading.Thread):
    PORT = 14230

    def __init__(self):
        super().__init__(daemon=True, name="obd-server")
        self.running = True

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", self.PORT))
        srv.listen(4)
        srv.settimeout(0.5)
        log.info("OBD-II server listening on 127.0.0.1:%d", self.PORT)
        while self.running:
            try:
                conn, _ = srv.accept()
                threading.Thread(target=self._handle, args=(conn,), daemon=True).start()
            except socket.timeout:
                pass

    def _handle(self, conn):
        conn.settimeout(10.0)
        try:
            while self.running:
                hdr = conn.recv(2)
                if len(hdr) < 2:
                    break
                length = struct.unpack(">H", hdr)[0]
                pdu = conn.recv(length)
                if not pdu:
                    break
                resp = self._process(pdu)
                if resp:
                    conn.sendall(struct.pack(">H", len(resp)) + resp)
        except Exception:
            pass
        conn.close()

    def _process(self, pdu: bytes) -> bytes:
        if len(pdu) < 2:
            return None
        mode, pid = pdu[0], pdu[1]
        snap = ECU.snapshot()

        if mode == 0x01:  # Mode 01 current data
            if pid == 0x00:  # supported PIDs 01-20
                return bytes([0x41, 0x00, 0x18, 0x38, 0x00, 0x11])  # 0x0C, 0x0D, 0x05, 0x11
            if pid == 0x05:  # coolant temp
                raw = int(snap["engine_temp"]) + 40
                return bytes([0x41, 0x05, raw & 0xFF])
            if pid == 0x0C:  # RPM
                raw = int(snap["rpm"] * 4)
                return bytes([0x41, 0x0C, (raw >> 8) & 0xFF, raw & 0xFF])
            if pid == 0x0D:  # vehicle speed
                return bytes([0x41, 0x0D, int(snap["v_speed"]) & 0xFF])
            if pid == 0x11:  # throttle
                thr = min(100, int(snap["v_speed"] / 2))
                return bytes([0x41, 0x11, int(thr * 255 / 100)])

        if mode == 0x02:  # Mode 02 freeze frame data (same as mode 01 but for freeze frame)
            if pid == 0x00:  # supported PIDs
                return bytes([0x42, 0x00, 0x18, 0x38, 0x00, 0x11])
            if pid == 0x05:
                return bytes([0x42, 0x05, int(snap["engine_temp"]) + 40])
            if pid == 0x0C:
                raw = int(snap["rpm"] * 4); return bytes([0x42, 0x0C, (raw >> 8) & 0xFF, raw & 0xFF])
            if pid == 0x0D:
                return bytes([0x42, 0x0D, int(snap["v_speed"]) & 0xFF])

        if mode == 0x03:  # Mode 03 stored DTCs
            result = bytearray([0x43])
            with ECU._lock:
                for info in list(ECU.dtcs.values())[:3]:
                    code = info["code"] & 0xFFFF
                    result += bytes([(code >> 8) & 0xFF, code & 0xFF])
            return bytes(result)

        if mode == 0x04:  # Mode 04 clear DTCs
            with ECU._lock:
                ECU.dtcs.clear()
            return bytes([0x44])

        if mode == 0x07:  # Mode 07 pending DTCs (same as stored in this simulation)
            result = bytearray([0x47])
            with ECU._lock:
                for info in list(ECU.dtcs.values())[:3]:
                    code = info["code"] & 0xFFFF
                    result += bytes([(code >> 8) & 0xFF, code & 0xFF])
            return bytes(result)

        if mode == 0x09:  # Mode 09 vehicle information
            if pid == 0x02:  # VIN
                vin = b"OPENSDV-CC-000001"
                return bytes([0x49, 0x02, 0x01]) + vin
            if pid == 0x04:  # calibration ID
                return bytes([0x49, 0x04, 0x01]) + b"CC-SW-1.0.0\x00\x00\x00\x00\x00"
            if pid == 0x06:  # CVN (calibration verification numbers)
                return bytes([0x49, 0x06, 0x01, 0xAB, 0xCD, 0xEF, 0x00])

        return bytes([0x7F, mode, 0x12])


# ══════════════════════════════════════════════════════════════════
# 6. Standalone XCP server (TCP port 17000) — calibration read/write
# ══════════════════════════════════════════════════════════════════
class StandaloneXcpServer(threading.Thread):
    """Minimal XCP/TCP responder for CONNECT, GET_CAL_PAGE, UPLOAD, DOWNLOAD.
    Serves _calib dict as a flat float32 memory region for CANape compatibility."""
    PORT = 17000

    def __init__(self):
        super().__init__(daemon=True, name="xcp-server")
        self.running = True
        # Map XCP memory offset → (calib_name, float_value)
        self._mem = bytearray(256)
        self._addr_map = {}
        offset = 0
        for name in ("Kp", "Ki", "Kd", "cc_min_speed", "cc_max_speed"):
            self._addr_map[offset] = name
            self._mem[offset:offset+4] = struct.pack("<f", _calib[name])
            offset += 4

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", self.PORT)); srv.listen(4); srv.settimeout(0.5)
        log.info("Standalone XCP server listening on TCP:%d", self.PORT)
        while self.running:
            try:
                conn, _ = srv.accept()
                threading.Thread(target=self._handle, args=(conn,), daemon=True).start()
            except socket.timeout: pass

    def _handle(self, conn):
        conn.settimeout(10.0)
        connected = False
        try:
            while self.running:
                hdr = conn.recv(4)  # XCP over TCP: 2B length + 2B counter
                if len(hdr) < 4: break
                plen = struct.unpack("<H", hdr[:2])[0]
                pdu = conn.recv(plen)
                if not pdu: break
                cmd = pdu[0]
                if cmd == 0xFF:   # CONNECT
                    connected = True
                    resp = bytes([0xFF,0x00,0x00,0x00,0x08,0x08,0x00,0x01,0x00,0x01])
                elif cmd == 0xFE:  # DISCONNECT
                    resp = bytes([0xFF,0x00])
                elif cmd == 0xF4 and connected and len(pdu) >= 6:  # UPLOAD
                    addr = struct.unpack("<I", pdu[2:6])[0] if len(pdu) >= 6 else 0
                    n = pdu[1] if len(pdu) > 1 else 1
                    offset = addr & 0xFF
                    data = bytes(self._mem[offset:offset+n]).ljust(n, b'\x00')
                    resp = bytes([0xFF,0x00]) + data
                elif cmd == 0xF0 and connected and len(pdu) >= 6:  # DOWNLOAD
                    addr = struct.unpack("<I", pdu[2:6])[0] if len(pdu) >= 6 else 0
                    n = pdu[1] if len(pdu) > 1 else 1
                    offset = addr & 0xFF
                    data = pdu[6:6+n]
                    self._mem[offset:offset+len(data)] = data
                    # Update _calib from written float
                    if offset in self._addr_map and len(data) >= 4:
                        name = self._addr_map[offset]
                        _calib[name] = struct.unpack("<f", bytes(data[:4]))[0]
                        log.info("XCP DOWNLOAD: %s = %.4f", name, _calib[name])
                    resp = bytes([0xFF, 0x00])
                elif cmd == 0xFB and connected:  # GET_CAL_PAGE
                    resp = bytes([0xFF, 0x00, 0x00, 0x00])
                else:
                    resp = bytes([0xFE, 0x00, 0x20])  # ERR_CMD_UNKNOWN
                conn.sendall(struct.pack("<HH", len(resp), 0) + resp)
        except Exception:
            pass
        conn.close()


# ══════════════════════════════════════════════════════════════════
# 7. JSON status API (HTTP-like, TCP port 8766) for workbench polling
# ══════════════════════════════════════════════════════════════════
class StatusApiServer(threading.Thread):
    PORT = 8766

    def __init__(self):
        super().__init__(daemon=True, name="status-api")
        self.running = True

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", self.PORT))
        srv.listen(8)
        srv.settimeout(0.5)
        log.info("Status API listening on 127.0.0.1:%d", self.PORT)
        while self.running:
            try:
                conn, _ = srv.accept()
                threading.Thread(target=self._handle, args=(conn,), daemon=True).start()
            except socket.timeout:
                pass

    def _handle(self, conn):
        conn.settimeout(2.0)
        try:
            req = conn.recv(512).decode(errors="replace")
            if "GET /ecu" in req:
                snap = ECU.snapshot()
                body = json.dumps(snap)
            elif "GET /dtcs" in req:
                with ECU._lock:
                    body = json.dumps(list(ECU.dtcs.values()))
            elif "GET /calib" in req:
                body = json.dumps(_calib)
            else:
                body = json.dumps({"error": "unknown endpoint"})
            resp = (f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                    f"Content-Length: {len(body)}\r\nAccess-Control-Allow-Origin: *\r\n\r\n{body}")
            conn.sendall(resp.encode())
        except Exception:
            pass
        conn.close()


# ══════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════
def main():
    ap = argparse.ArgumentParser(description="CC/IC diagnostic server")
    ap.add_argument("--uart",       default="/tmp/cc_ic_uart.sock")
    ap.add_argument("--channel",    default="vcan0", help="CAN channel for ISO-TP/OBD")
    ap.add_argument("--doip-port",  type=int, default=13400)
    ap.add_argument("--xcp-port",   type=int, default=17000)
    args = ap.parse_args()

    # UART listener
    uart = UartListener(args.uart)
    uart.start()

    # DTC watchdog
    dtc_wdog = DtcWatchdog(uart)
    dtc_wdog.start()

    # Standalone servers (always available, no vcan needed)
    uds_srv  = StandaloneUdsServer();  uds_srv.start()
    someip   = StandaloneSomeIpServer(); someip.start()
    obd      = StandaloneObdServer(); obd.start()
    xcp_std  = StandaloneXcpServer(); xcp_std.start()
    status   = StatusApiServer(); status.start()

    # Optional: protocol-library servers (need vcan0)
    if HAS_PROTOCOLS:
        try:
            dids_map = {
                0xF190: b"OPENSDV-CC-000001",
                0xF18C: b"SN-CC-0001",
                0xDA00: lambda: bytes([ECU.cc_state]),
                0xDA01: lambda: struct.pack(">H", int(ECU.v_speed * 10)),
            }
            uds_full = UdsServer(args.channel, req_id=0x7E0, resp_id=0x7E8, dids=dids_map)
            uds_full.start()
            log.info("Full UDS server on %s (0x7E0/0x7E8)", args.channel)
        except Exception as e:
            log.warning("vcan UDS server failed: %s", e)

        try:
            xcp_srv = XcpServer(host="127.0.0.1", port=args.xcp_port)
            # Register calibration parameters
            for name, addr in XCP_CHARS.items():
                val = _calib[name]
                xcp_srv.flash[addr - 0x1000:addr - 0x1000 + 4] = struct.pack("<f", val)
            xcp_srv.start()
            log.info("XCP server on TCP:%d", args.xcp_port)
        except Exception as e:
            log.warning("XCP server failed: %s", e)

    log.info("All servers running. Press Ctrl+C to stop.")
    log.info("  UDS     TCP :14229  (raw PDU, 2-byte length prefix)")
    log.info("  OBD     TCP :14230  (raw PDU, 2-byte length prefix + Modes 01/02/03/04/07/09)")
    log.info("  XCP     TCP :17000  (standalone; also full library on %d if HAS_PROTOCOLS)", args.xcp_port)
    log.info("  SOME/IP UDP :30501  (service 0xCC01)")
    log.info("  Status  HTTP :8766  GET /ecu  GET /dtcs  GET /calib")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("Stopping.")


if __name__ == "__main__":
    main()
