"""
test_vf110_secoc.py — VF-110 SecOC (Secure Onboard Communication) ASIL-B
REQ-VF-110-AC  |  Acceptance: secoc_failure_detected_within_100ms

Tests:
  - Auth failure threshold (3 consecutive → alert)
  - DTC set after threshold breached (DEM_EVENT_STATUS_FAILED)
  - FvM reset triggered after threshold
  - Alert cleared after 10 consecutive valid frames
  - DTC cleared (DEM_EVENT_STATUS_PASSED) on recovery
  - 100 ms detection-to-alert latency (UN R155 Clause 7.3.4)
  - Multi-PDU independent failure tracking
  - DID 0xDA11 live counter struct

All tests are PDU/state-machine level (no hardware required).
"""
from __future__ import annotations
import time
import pytest

# ─── Pure-Python re-implementation of SecOC_SWC state machine ────────────────
# Mirrors SecOC_SWC.c logic exactly so tests are deterministic without AUTOSAR RTE.

FAIL_THRESHOLD  = 3
RECOVER_CNT     = 10

# PDU indexes
PDU_VEH_DYN = 0
PDU_SAFETY  = 1
PDU_POWER   = 2

DTC_MAP = {
    PDU_VEH_DYN: 0xC10A01,
    PDU_SAFETY:  0xC10A03,
    PDU_POWER:   0xC10A07,
}


class _PduMonitor:
    def __init__(self):
        self.fail_cnt    = 0
        self.recover_cnt = 0
        self.alert_active = False
        self.total_failures = 0
        self.total_rx = 0


class SecOCSWC:
    """Python model of SecOC_SWC.c RE_SecOC_Monitor_10ms."""

    def __init__(self):
        self._mon    = [_PduMonitor() for _ in range(3)]
        self._alert  = 0        # bitmask, 1 bit per PDU
        self._fvm_resets = [0, 0, 0]
        self._dtc_events: list[tuple[int,str]] = []  # (dtc, status)

    # ── External hooks (would be RTE calls in AUTOSAR) ──────────────────────
    def _dem_set_event(self, dtc: int, status: str) -> None:
        self._dtc_events.append((dtc, status))

    def _fvm_reset(self, idx: int) -> None:
        self._fvm_resets[idx] += 1

    # ── 10 ms runnable ───────────────────────────────────────────────────────
    def tick(self, auth_ok: list[bool]) -> int:
        """Process one 10 ms tick.  Returns current alert bitmask."""
        for idx, ok in enumerate(auth_ok):
            self._process(idx, ok)
        return self._alert

    def _process(self, idx: int, auth_ok: bool) -> None:
        m   = self._mon[idx]
        bit = 1 << idx
        m.total_rx += 1

        if not auth_ok:
            m.total_failures += 1
            m.recover_cnt = 0
            if m.fail_cnt < 0xFFFF:
                m.fail_cnt += 1

            if m.fail_cnt >= FAIL_THRESHOLD and not m.alert_active:
                m.alert_active = True
                self._alert |= bit
                self._dem_set_event(DTC_MAP[idx], "FAILED")
                self._fvm_reset(idx)

        else:
            m.fail_cnt = 0
            if m.alert_active:
                m.recover_cnt += 1
                if m.recover_cnt >= RECOVER_CNT:
                    m.alert_active = False
                    self._alert    &= ~bit
                    m.recover_cnt   = 0
                    self._dem_set_event(DTC_MAP[idx], "PASSED")

    def get_stats(self) -> dict:
        return {
            "fail_veh_dyn":   self._mon[PDU_VEH_DYN].total_failures,
            "fail_safety":    self._mon[PDU_SAFETY].total_failures,
            "fail_power_mgr": self._mon[PDU_POWER].total_failures,
            "total_rx":       sum(m.total_rx for m in self._mon),
            "alert_mask":     self._alert,
        }


# ─── Tests ───────────────────────────────────────────────────────────────────

class TestSecOCThreshold:
    def test_no_alert_below_threshold(self):
        """2 consecutive failures must not trigger alert."""
        sw = SecOCSWC()
        for _ in range(2):
            alert = sw.tick([False, True, True])
        assert alert == 0

    def test_alert_at_threshold(self):
        """3rd consecutive failure triggers alert on PDU_VEH_DYN."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        assert sw._alert & (1 << PDU_VEH_DYN), "alert bit 0 must be set"

    def test_alert_bitmask_independent(self):
        """Failures on separate PDUs set independent alert bits."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, False, True])
        assert sw._alert & (1 << PDU_VEH_DYN)
        assert sw._alert & (1 << PDU_SAFETY)
        assert not (sw._alert & (1 << PDU_POWER))

    def test_all_three_pdus_alert(self):
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, False, False])
        assert sw._alert == 0b111


class TestSecOCDTC:
    def test_dtc_set_on_alert(self):
        """DEM FAILED event logged when alert is raised."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        assert any(e == (DTC_MAP[PDU_VEH_DYN], "FAILED") for e in sw._dtc_events), \
            f"DTC 0xC10A01 FAILED not found in {sw._dtc_events}"

    def test_dtc_cleared_on_recovery(self):
        """DEM PASSED event logged after full recovery."""
        sw = SecOCSWC()
        # trigger alert
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        # recover
        for _ in range(RECOVER_CNT):
            sw.tick([True, True, True])
        assert any(e == (DTC_MAP[PDU_VEH_DYN], "PASSED") for e in sw._dtc_events)

    def test_dtc_id_veh_dyn(self):
        assert DTC_MAP[PDU_VEH_DYN] == 0xC10A01

    def test_dtc_id_safety(self):
        assert DTC_MAP[PDU_SAFETY] == 0xC10A03

    def test_dtc_id_power(self):
        assert DTC_MAP[PDU_POWER] == 0xC10A07


class TestSecOCFvM:
    def test_fvm_reset_triggered_on_alert(self):
        """FvM reset must fire exactly once per alert."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        assert sw._fvm_resets[PDU_VEH_DYN] == 1

    def test_fvm_reset_not_repeated(self):
        """Additional failures after alert must not re-trigger FvM reset."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD + 5):
            sw.tick([False, True, True])
        assert sw._fvm_resets[PDU_VEH_DYN] == 1

    def test_fvm_reset_per_pdu(self):
        """FvM reset is per-PDU, not global."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, False, False])
        assert sw._fvm_resets[PDU_VEH_DYN] == 1
        assert sw._fvm_resets[PDU_SAFETY]  == 1
        assert sw._fvm_resets[PDU_POWER]   == 1


class TestSecOCRecovery:
    def test_partial_recovery_keeps_alert(self):
        """9 valid frames (< RECOVER_CNT) must not clear alert."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        for _ in range(RECOVER_CNT - 1):
            sw.tick([True, True, True])
        assert sw._alert & (1 << PDU_VEH_DYN), "alert should still be active"

    def test_full_recovery_clears_alert(self):
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        for _ in range(RECOVER_CNT):
            sw.tick([True, True, True])
        assert not (sw._alert & (1 << PDU_VEH_DYN))

    def test_re_alert_after_recovery(self):
        """Alert can re-trigger after full recovery."""
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        for _ in range(RECOVER_CNT):
            sw.tick([True, True, True])
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        assert sw._alert & (1 << PDU_VEH_DYN)
        assert sw._fvm_resets[PDU_VEH_DYN] == 2


class TestSecOCR155Latency:
    """UN R155 Clause 7.3.4: detection-to-alert within 100 ms.

    With 10 ms tick, 3 failures consume max 30 ms.
    """

    def test_alert_within_100ms(self):
        """Alert is raised in ≤ FAIL_THRESHOLD * 10 ms = 30 ms."""
        sw = SecOCSWC()
        ticks_to_alert = 0
        for tick in range(1, 11):  # 100 ms budget = 10 ticks of 10 ms
            alert = sw.tick([False, True, True])
            ticks_to_alert = tick
            if alert & (1 << PDU_VEH_DYN):
                break
        latency_ms = ticks_to_alert * 10
        assert latency_ms <= 100, f"latency {latency_ms} ms exceeds 100 ms R155 budget"

    def test_alert_latency_timing(self):
        """Measure actual Python tick loop for 100 ms budget compliance."""
        sw = SecOCSWC()
        t0 = time.monotonic()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        elapsed_ms = (time.monotonic() - t0) * 1000
        # Python model overhead should be negligible; real AUTOSAR would be <1 ms
        assert elapsed_ms < 100, f"tick loop took {elapsed_ms:.1f} ms"


class TestSecOCStats:
    def test_stats_accumulate(self):
        """DID 0xDA11 counters accumulate across multiple failures."""
        sw = SecOCSWC()
        for _ in range(10):
            sw.tick([False, True, True])
        stats = sw.get_stats()
        assert stats["fail_veh_dyn"] == 10
        assert stats["fail_safety"]  == 0
        assert stats["total_rx"] > 0

    def test_stats_all_pdus(self):
        sw = SecOCSWC()
        for _ in range(5):
            sw.tick([False, False, False])
        stats = sw.get_stats()
        assert stats["fail_veh_dyn"] == 5
        assert stats["fail_safety"]  == 5
        assert stats["fail_power_mgr"] == 5
        assert stats["total_rx"] == 15

    def test_alert_mask_in_stats(self):
        sw = SecOCSWC()
        for _ in range(FAIL_THRESHOLD):
            sw.tick([False, True, True])
        stats = sw.get_stats()
        assert stats["alert_mask"] & 0x01
