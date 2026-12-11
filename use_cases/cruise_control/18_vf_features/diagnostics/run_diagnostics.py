#!/usr/bin/env python3
"""
run_diagnostics.py — Diagnostic Extension test runner (SYS-VF-400..404 / SW-DIAG-001..005).

Runs against the live QNX ECU over DoIP (start it with QNX/images/qemu-x86/run_qnx_qemu.sh --bg). Each test case
derives its verdict from what the ECU returns; there is no offline pass. If the ECU cannot be reached every case
is reported as ERROR and the exit status is 2.

  TC-DIAG-001  ReadDID 0x0200 / 0x0202 / 0x0203 in extended session; refused in default   (SW-DIAG-001)
  TC-DIAG-002  WriteDID 0x0201 / 0x0204: NRC 0x33 without SA, stored after SA              (SW-DIAG-002)
  TC-DIAG-003  RoutineControl 0x0101..0x0103: NRC 0x22 in default, positive in extended    (SW-DIAG-003)
  TC-DIAG-004  SecurityAccess level 1: seed refused in default, valid key unlocks,
               wrong key refused (key = 32-bit seed XOR 0xA5A5A5A5)                        (SW-DIAG-004)
  TC-DIAG-005  Sessions: Default -> Extended -> Programming; Programming refused from Default  (SW-DIAG-005)
               (the 5 s session timeout is covered in 08_integration_tests/test_qnx_diag_extended.py)

Usage:
    python3 run_diagnostics.py [--html report.html] [--ecu-host localhost]
"""
import argparse
import os
import socket
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
PROJ = HERE.parent.parent.parent.parent
sys.path.insert(0, str(PROJ))

from opensdv.testing.tfs_report import write_html_report  # noqa: E402

DOIP_HOST = os.environ.get("QNX_ECU_HOST", "localhost")
DOIP_PORT = int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))
SA_KEY_XOR = 0xA5A5A5A5


def _frame(ptype, payload=b""):
    return struct.pack(">BBHI", 0x02, 0xFD, ptype, len(payload)) + payload


class Ecu:
    """One DoIP connection = one diagnostic session on the ECU (a new connection starts in default session)."""

    def __init__(self, host, port):
        self.s = socket.create_connection((host, port), timeout=3)
        self.s.settimeout(2.0)
        self.s.sendall(_frame(0x0005, struct.pack(">HB", 0x0E80, 0x00) + b"\x00" * 4))
        self._read_frame()

    def _read_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.s.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("connection closed")
            buf += chunk
        return buf

    def _read_frame(self):
        hdr = self._read_exact(8)
        ptype = struct.unpack(">H", hdr[2:4])[0]
        return ptype, self._read_exact(struct.unpack(">I", hdr[4:8])[0])

    def uds(self, req: bytes) -> bytes:
        self.s.sendall(_frame(0x8001, struct.pack(">HH", 0x0E80, 0x0001) + req))
        while True:
            ptype, body = self._read_frame()
            if ptype == 0x8001:
                return body[4:]

    def extended(self):
        assert self.uds(b"\x10\x03")[:1] == b"\x50", "extended session refused"
        return self

    def unlock(self):
        r = self.uds(b"\x27\x01")
        assert r[:2] == b"\x67\x01", f"seed refused: {r.hex()}"
        key = struct.unpack(">I", r[2:6])[0] ^ SA_KEY_XOR
        r = self.uds(b"\x27\x02" + struct.pack(">I", key))
        assert r[:2] == b"\x67\x02", f"key refused: {r.hex()}"

    def close(self):
        self.s.close()


def nrc(resp, sid):
    return resp[2] if len(resp) == 3 and resp[0] == 0x7F and resp[1] == sid else None


# Each check opens its own connection and returns a list of (description, ok) pairs.
def tc_001(e):
    out = []
    out.append(("default session refuses 0x0200 (NRC 0x7F)", nrc(e.uds(b"\x22\x02\x00"), 0x22) == 0x7F))
    e.extended()
    r = e.uds(b"\x22\x02\x00")
    out.append(("0x0200 LaneCalibOffset: 1 signed byte", r[:3] == b"\x62\x02\x00" and len(r) == 4))
    r = e.uds(b"\x22\x02\x02")
    out.append(("0x0202 Odometer: uint24", r[:3] == b"\x62\x02\x02" and len(r) == 6))
    r = e.uds(b"\x22\x02\x03")
    out.append(("0x0203 TripResetFlag: 1 byte", r[:3] == b"\x62\x02\x03" and len(r) == 4))
    return out


def tc_002(e):
    e.extended()
    out = [("write 0x0201 without SA -> NRC 0x33", nrc(e.uds(b"\x2E\x02\x01\x10"), 0x2E) == 0x33),
           ("write 0x0204 without SA -> NRC 0x33", nrc(e.uds(b"\x2E\x02\x04\x10"), 0x2E) == 0x33)]
    e.unlock()
    out.append(("write 0x0201 after SA is accepted", e.uds(b"\x2E\x02\x01\xFB") == b"\x6E\x02\x01"))
    out.append(("0x0201 reads back the written value", e.uds(b"\x22\x02\x01")[3:4] == b"\xFB"))
    out.append(("write 0x0204 after SA is accepted", e.uds(b"\x2E\x02\x04\x07") == b"\x6E\x02\x04"))
    out.append(("0x0200 reads back the 0x0204 value", e.uds(b"\x22\x02\x00")[3:4] == b"\x07"))
    return out


def tc_003(e):
    out = []
    for rid in (0x0101, 0x0102, 0x0103):
        req = bytes([0x31, 0x01, rid >> 8, rid & 0xFF])
        out.append((f"routine 0x{rid:04X} in default session -> NRC 0x22", nrc(e.uds(req), 0x31) == 0x22))
    e.extended()
    for rid in (0x0101, 0x0102, 0x0103):
        req = bytes([0x31, 0x01, rid >> 8, rid & 0xFF])
        out.append((f"routine 0x{rid:04X} in extended session -> positive", e.uds(req)[:1] == b"\x71"))
    return out


def tc_004(e):
    out = [("seed request in default session refused", nrc(e.uds(b"\x27\x01"), 0x27) == 0x22)]
    e.extended()
    r = e.uds(b"\x27\x01")
    seed = struct.unpack(">I", r[2:6])[0]
    out.append(("wrong key -> NRC 0x35",
                nrc(e.uds(b"\x27\x02" + struct.pack(">I", (seed ^ SA_KEY_XOR) ^ 1)), 0x27) == 0x35))
    e.unlock()
    out.append(("correct key unlocks WriteDID", e.uds(b"\x2E\x02\x01\x01") == b"\x6E\x02\x01"))
    return out


def tc_005(e):
    out = [("Programming refused from default (NRC 0x22)", nrc(e.uds(b"\x10\x02"), 0x10) == 0x22),
           ("unknown session refused (NRC 0x12)", nrc(e.uds(b"\x10\x7F"), 0x10) == 0x12),
           ("Default -> Extended", e.uds(b"\x10\x03")[:2] == b"\x50\x03"),
           ("Extended -> Programming", e.uds(b"\x10\x02")[:2] == b"\x50\x02")]
    return out


CASES = [("TC-DIAG-001  ReadDID 0x0200/0x0202/0x0203 (SW-DIAG-001)", tc_001),
         ("TC-DIAG-002  WriteDID 0x0201/0x0204 need SA (SW-DIAG-002)", tc_002),
         ("TC-DIAG-003  RoutineControl 0x0101..0x0103 (SW-DIAG-003)", tc_003),
         ("TC-DIAG-004  SecurityAccess level 1 (SW-DIAG-004)", tc_004),
         ("TC-DIAG-005  Session transitions (SW-DIAG-005)", tc_005)]


def run_tests(host, port):
    results = []
    for name, fn in CASES:
        t0 = time.monotonic()
        try:
            e = Ecu(host, port)
        except OSError as ex:
            msg = f"ECU unreachable at {host}:{port}: {ex}"
            results.append({"name": name, "verdict": "error", "message": msg,
                            "steps": [{"id": name[:10], "verdict": "error", "message": msg}],
                            "duration_s": time.monotonic() - t0})
            continue
        try:
            checks = fn(e)
            steps = [{"id": f"{name[:10]}.{i + 1}", "verdict": "pass" if ok else "fail", "message": d}
                     for i, (d, ok) in enumerate(checks)]
            verdict = "pass" if all(ok for _, ok in checks) else "fail"
            msg = f"{sum(ok for _, ok in checks)}/{len(checks)} checks passed"
        except Exception as ex:  # a protocol error is a failure, not a pass
            steps, verdict, msg = [{"id": name[:10], "verdict": "error", "message": repr(ex)}], "error", repr(ex)
        finally:
            e.close()
        results.append({"name": name, "verdict": verdict, "message": msg, "steps": steps,
                        "duration_s": time.monotonic() - t0})
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=str(HERE / "diagnostics_report.html"))
    ap.add_argument("--ecu-host", default=DOIP_HOST)
    ap.add_argument("--ecu-port", type=int, default=DOIP_PORT)
    args = ap.parse_args()

    print("\n  openSDV — Diagnostic Extension (SYS-VF-400..404)\n  " + "─" * 50)
    results = run_tests(args.ecu_host, args.ecu_port)
    n_pass = sum(1 for r in results if r["verdict"] == "pass")
    for r in results:
        icon = "✓" if r["verdict"] == "pass" else "✗"
        print(f"  [{icon}] {r['name']:<62}  ({r['verdict'].upper()})  {r['message']}")
    print(f"\n  Results: {n_pass} PASS  {len(results) - n_pass} not passed  ({n_pass}/{len(results)})\n")
    write_html_report(results, args.html, suite_name="Diagnostic Extension — Read/Write/Routine/Cal (VF-400..404)")
    print(f"  HTML report: {args.html}")
    if all(r["verdict"] == "error" for r in results):
        return 2
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
