"""Diagnostic Event Manager (DEM) — ISO 14229-1 / AUTOSAR DEM subset.

The DEM sits between ECU application logic and the UDS server. The application
calls ``report_event(dtc_code, "failed" | "passed")``; the DEM applies debounce
and aging rules, maintains the DTC status byte, captures a freeze frame on first
confirmation, and synchronises with an attached ``UdsServer``.

DTC status byte (ISO 14229-1 Table D.1):
  bit 0  testFailed              (TF)   — most-recent test failed
  bit 1  testFailedThisMonCycle  (TFTMC)
  bit 2  pendingDTC              (PDTC) — failed in current/last monitoring cycle
  bit 3  confirmedDTC            (CDTC) — debounce threshold crossed
  bit 4  testNotCompletedSinceLastClear (TNCTSLC)
  bit 5  testFailedSinceLastClear (TFSLC)
  bit 6  testNotCompletedThisMonCycle  (TNCTHMC)
  bit 7  warningIndicatorRequested     (WIR) — optional

Debounce (threshold-based):
  ``fail_threshold``  — consecutive failures before TF=1 and CDTC=1
  ``pass_threshold``  — consecutive passes before DTC is healed (TF=0, PDTC=0)

Aging:
  ``age_threshold``   — DTC ages out (removed) after this many consecutive
                        passing drive cycles once it is healed

Freeze frame capture:
  When a DTC first transitions to confirmed (CDTC=1) the DEM records a snapshot
  of the values supplied via ``did_snapshot`` (a dict {did_id: bytes}).  The
  snapshot is stored as record 0x01 in ``UdsServer.freeze_frames`` so that
  ``0x19 / 0x04`` can retrieve it.

Usage::

    server = UdsServer("vcan0")
    dem = DiagnosticEventManager(server, fail_threshold=3, pass_threshold=2)

    dem.register_dtc(0xC04387, did_snapshot={0xF190: server.dids[0xF190]})
    dem.report_event(0xC04387, "failed")  # fail 1
    dem.report_event(0xC04387, "failed")  # fail 2
    dem.report_event(0xC04387, "failed")  # fail 3 → confirmed, freeze frame captured
    # server.dtcs[0xC04387] is now set, server.freeze_frames[0xC04387][0x01] holds the snapshot
"""
from __future__ import annotations
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

# DTC status byte bit masks
TF     = 0x01   # testFailed
TFTMC  = 0x02   # testFailedThisMonitoringCycle
PDTC   = 0x04   # pendingDTC
CDTC   = 0x08   # confirmedDTC
TNCTSLC = 0x10  # testNotCompletedSinceLastClear
TFSLC  = 0x20   # testFailedSinceLastClear
TNCTHMC = 0x40  # testNotCompletedThisMonitoringCycle
WIR    = 0x80   # warningIndicatorRequested


@dataclass
class _DtcEntry:
    fail_threshold: int
    pass_threshold: int
    age_threshold: int
    did_snapshot: Dict[int, bytes]  # {did_id: bytes} to capture on confirmation
    on_confirm: Optional[Callable]  # called when CDTC first set

    # runtime state
    status: int = 0x50               # TNCTSLC=1, TNCTHMC=1 (not yet tested)
    fail_count: int = 0
    pass_count: int = 0
    age_count: int = 0               # passing drive cycles since healed
    confirmed_ever: bool = False
    aged_out: bool = False


class DiagnosticEventManager:
    """Threshold-based DEM with aging and freeze-frame capture.

    Parameters
    ----------
    server : UdsServer or None
        Attached UDS server. When set, ``dtcs`` and ``freeze_frames`` are kept
        in sync automatically. Pass None for standalone use.
    fail_threshold : int
        Consecutive failures before confirming a DTC (default 3).
    pass_threshold : int
        Consecutive passes before healing a DTC (default 2).
    age_threshold : int
        Passing drive cycles before an aged-out DTC is removed (default 40).
    """

    def __init__(self, server=None, *,
                 fail_threshold: int = 3,
                 pass_threshold: int = 2,
                 age_threshold: int = 40):
        self._server = server
        self._fail_threshold = fail_threshold
        self._pass_threshold = pass_threshold
        self._age_threshold = age_threshold
        self._dtcs: Dict[int, _DtcEntry] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    def register_dtc(self, code: int, *,
                     fail_threshold: Optional[int] = None,
                     pass_threshold: Optional[int] = None,
                     age_threshold: Optional[int] = None,
                     did_snapshot: Optional[Dict[int, bytes]] = None,
                     on_confirm: Optional[Callable] = None):
        """Register a DTC. Must be called before reporting events for it."""
        with self._lock:
            self._dtcs[code] = _DtcEntry(
                fail_threshold=fail_threshold if fail_threshold is not None else self._fail_threshold,
                pass_threshold=pass_threshold if pass_threshold is not None else self._pass_threshold,
                age_threshold=age_threshold if age_threshold is not None else self._age_threshold,
                did_snapshot=dict(did_snapshot) if did_snapshot else {},
                on_confirm=on_confirm,
            )

    # ------------------------------------------------------------------
    # Event reporting
    # ------------------------------------------------------------------

    def report_event(self, code: int, event: str):
        """Report a monitor result for a DTC.

        Parameters
        ----------
        code : int
            DTC code (3 bytes, e.g. 0xC04387).
        event : str
            ``"failed"`` or ``"passed"``.
        """
        with self._lock:
            if code not in self._dtcs:
                # Auto-register with defaults on first report
                self._dtcs[code] = _DtcEntry(
                    fail_threshold=self._fail_threshold,
                    pass_threshold=self._pass_threshold,
                    age_threshold=self._age_threshold,
                    did_snapshot={},
                    on_confirm=None,
                )
            entry = self._dtcs[code]
            if event == "failed":
                self._handle_failed(code, entry)
            else:
                self._handle_passed(code, entry)
            self._sync_server(code, entry)

    def new_drive_cycle(self):
        """Signal start of a new drive cycle (advances aging counters)."""
        with self._lock:
            for code, entry in list(self._dtcs.items()):
                # Clear per-cycle bits
                entry.status &= ~(TFTMC | TNCTHMC)
                entry.status |= TNCTHMC   # not yet completed this monitoring cycle

                # Advance aging for healed DTCs
                if not (entry.status & TF) and (entry.status & CDTC):
                    entry.age_count += 1
                    if entry.age_count >= entry.age_threshold:
                        entry.aged_out = True
                        entry.status &= ~(TF | TFTMC | PDTC | CDTC | TFSLC | WIR)
                        self._sync_server(code, entry)

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def status(self, code: int) -> int:
        """Return the DTC status byte (0 if not registered)."""
        with self._lock:
            e = self._dtcs.get(code)
            return e.status if e else 0

    def is_confirmed(self, code: int) -> bool:
        return bool(self.status(code) & CDTC)

    def is_active(self, code: int) -> bool:
        return bool(self.status(code) & TF)

    def snapshot_all(self) -> Dict[int, dict]:
        """Return a dict {code: {status, fail_count, pass_count, age_count}} for all DTCs."""
        with self._lock:
            return {
                code: {
                    "status": entry.status,
                    "fail_count": entry.fail_count,
                    "pass_count": entry.pass_count,
                    "age_count": entry.age_count,
                    "confirmed": bool(entry.status & CDTC),
                    "active": bool(entry.status & TF),
                }
                for code, entry in self._dtcs.items()
            }

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _handle_failed(self, code: int, entry: _DtcEntry):
        entry.fail_count += 1
        entry.pass_count = 0
        entry.age_count = 0
        entry.aged_out = False

        entry.status |= TFTMC            # failed this monitoring cycle
        entry.status &= ~TNCTHMC        # test completed this cycle
        entry.status &= ~TNCTSLC        # test completed since last clear

        # Pending: set on first failure in a cycle
        entry.status |= PDTC

        if entry.fail_count >= entry.fail_threshold:
            entry.status |= TF | CDTC | TFSLC
            previously_confirmed = entry.confirmed_ever
            entry.confirmed_ever = True
            if not previously_confirmed:
                self._capture_freeze_frame(code, entry)
                if entry.on_confirm:
                    entry.on_confirm(code)

    def _handle_passed(self, code: int, entry: _DtcEntry):
        entry.pass_count += 1
        entry.fail_count = 0

        entry.status &= ~TNCTHMC        # test completed this monitoring cycle
        entry.status &= ~TNCTSLC

        if entry.pass_count >= entry.pass_threshold:
            entry.status &= ~(TF | PDTC)   # healed: clear testFailed and pending

    def _capture_freeze_frame(self, code: int, entry: _DtcEntry):
        """Store freeze frame record 0x01 in the attached server."""
        if not entry.did_snapshot:
            return
        if self._server is not None:
            if not hasattr(self._server, "freeze_frames"):
                self._server.freeze_frames = {}
            self._server.freeze_frames.setdefault(code, {})[0x01] = dict(entry.did_snapshot)

    def _sync_server(self, code: int, entry: _DtcEntry):
        """Push current status byte to UdsServer.dtcs."""
        if self._server is None:
            return
        if entry.aged_out or not (entry.status & (TF | CDTC | PDTC | TFSLC)):
            # DTC is completely clear — remove from server
            self._server.dtcs.pop(code, None)
        else:
            self._server.dtcs[code] = entry.status
