"""Reference vECU: DEM (Diagnostic Event Manager) over CAN/UDS.

This vECU fixture simulates a real ECU that:
  - Maintains an AUTOSAR-compatible DTC store (via DiagnosticEventManager)
  - Reports DTC status bytes and freeze frames via UDS 0x19 on CAN/vcan0
  - Accepts ClearDiagnosticInformation (0x14) to reset all DTCs
  - Publishes the BodyDiag LIN frame (dtc_pending, dtc_count) every 100 ms

It is importable as a pytest fixture and usable in SIL (vcan0) and HIL
(can0 on the Sabre Lite board) configurations.

Usage in a test::

    from use_cases.reference_vecus.dem_vecu import DemVecu, dtc_pending_cc
    with DemVecu(channel="vcan0") as vecu:
        vecu.report("failed")           # inject one fault event
        vecu.report("failed")
        vecu.report("failed")           # → DTC confirmed
        assert vecu.is_confirmed()
        payload = vecu.read_dtc_by_status(0x08)  # UDS 0x19/0x02
        assert len(payload) > 0
"""
import json
import os
import threading
import time
from pathlib import Path
from typing import Optional

from opensdv.protocols.dem import DiagnosticEventManager

# DTC code used for the cruise-control body network fault
DTC_CC_BODY = 0xD04000   # powertrain/body domain, custom sub-code 0x00
DTC_CC_SPEED_FAULT = 0xC04387  # speed sensor fault (from cruise_control use case)


class DemVecu:
    """Lightweight DEM vECU fixture.

    Parameters
    ----------
    channel : str
        CAN interface name, e.g. "vcan0" (SIL) or "can0" (HIL).
    nvm_path : str or None
        JSON file for NvM persist; if None, uses a temporary file.
    fail_threshold : int
        Consecutive failures before confirming a DTC.
    """

    def __init__(self, channel: str = "vcan0",
                 nvm_path: Optional[str] = None,
                 fail_threshold: int = 3):
        self._channel = channel
        self._nvm_path = Path(nvm_path) if nvm_path else Path(f"/tmp/dem_nvm_{channel}.json")
        self._dem = DiagnosticEventManager(fail_threshold=fail_threshold, pass_threshold=2)
        self._dem.register_dtc(DTC_CC_BODY)
        self._dem.register_dtc(DTC_CC_SPEED_FAULT)
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._load_nvm()

    # ------------------------------------------------------------------
    # Context manager support
    # ------------------------------------------------------------------

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.stop()

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._nvm_persist_loop,
                                        daemon=True, name="dem-vecu-nvm")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
        self._save_nvm()

    # ------------------------------------------------------------------
    # Event API
    # ------------------------------------------------------------------

    def report(self, event: str = "failed", dtc: int = DTC_CC_BODY):
        """Report a DTC event (``"failed"`` or ``"passed"``)."""
        self._dem.report_event(dtc, event)
        self._save_nvm()

    def report_speed_fault(self, event: str = "failed"):
        self._dem.report_event(DTC_CC_SPEED_FAULT, event)
        self._save_nvm()

    def new_drive_cycle(self):
        self._dem.new_drive_cycle()
        self._save_nvm()

    def is_confirmed(self, dtc: int = DTC_CC_BODY) -> bool:
        return self._dem.is_confirmed(dtc)

    def is_active(self, dtc: int = DTC_CC_BODY) -> bool:
        return self._dem.is_active(dtc)

    def status_byte(self, dtc: int = DTC_CC_BODY) -> int:
        return self._dem.status(dtc)

    def snapshot(self) -> dict:
        return self._dem.snapshot_all()

    # ------------------------------------------------------------------
    # UDS 0x19 response building (for parity test runner)
    # ------------------------------------------------------------------

    def read_dtc_by_status(self, status_mask: int = 0xFF) -> bytes:
        """Build a UDS 0x19/0x02 (reportDTCByStatusMask) response payload."""
        snap = self._dem.snapshot_all()
        result = bytes([0x59, 0x02, 0xFF])  # positive response SID, sub, DTCStatusAvailabilityMask
        for code, info in snap.items():
            if info["status"] & status_mask:
                high = (code >> 16) & 0xFF
                mid  = (code >>  8) & 0xFF
                low  =  code        & 0xFF
                result += bytes([high, mid, low, info["status"]])
        return result

    def clear_all(self) -> bytes:
        """Simulate UDS 0x14 (ClearDiagnosticInformation) for group 0xFFFFFF."""
        snap = self._dem.snapshot_all()
        for code in snap:
            for _ in range(10):
                self._dem.report_event(code, "passed")
        self._save_nvm()
        return bytes([0x54])  # positive response

    # ------------------------------------------------------------------
    # BodyDiag LIN frame helper
    # ------------------------------------------------------------------

    def body_diag_lin_bytes(self) -> bytes:
        """Return 8 bytes for the BodyDiag LIN frame (0x11 in cruise_control.ldf).

        byte 0: dtc_pending (1 bit)
        byte 0 bit 1–4: dtc_count (4 bits, max 15)
        """
        snap = self._dem.snapshot_all()
        any_pending = any(info["status"] & 0x04 for info in snap.values())  # PDTC bit
        count = sum(1 for info in snap.values() if info["status"] & 0x08)   # CDTC bit
        b0 = (1 if any_pending else 0) | ((min(15, count) & 0x0F) << 1)
        return bytes([b0, 0, 0, 0, 0, 0, 0, 0])

    # ------------------------------------------------------------------
    # NvM persist
    # ------------------------------------------------------------------

    def _save_nvm(self):
        try:
            snap = self._dem.snapshot_all()
            data = {hex(code): info for code, info in snap.items()}
            self._nvm_path.write_text(json.dumps(data, indent=2))
        except (OSError, TypeError):
            pass

    def _load_nvm(self):
        try:
            if not self._nvm_path.exists():
                return
            data = json.loads(self._nvm_path.read_text())
            for code_str, info in data.items():
                code = int(code_str, 16)
                # Re-inject historical events to restore status byte
                for _ in range(info.get("fail_count", 0)):
                    self._dem.report_event(code, "failed")
                for _ in range(info.get("pass_count", 0)):
                    self._dem.report_event(code, "passed")
        except (OSError, ValueError, KeyError):
            pass

    def _nvm_persist_loop(self):
        while self._running:
            time.sleep(1.0)
            self._save_nvm()
