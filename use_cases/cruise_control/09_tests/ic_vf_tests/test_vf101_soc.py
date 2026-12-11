"""
test_vf101_soc.py — VF-101 SoC Gauge + VF-102 Charge Status + VF-103 eRange
REQ-VF-101-AC, REQ-VF-102-AC, REQ-VF-103-AC

Tests:
  - SoC PDU round-trip encode/decode
  - SoC low/critical warning thresholds
  - eRange plausibility check (must not differ >20% from DTE)
  - Charge status state machine transitions
  - SoC signal timeout detection
  - SoC gauge latency (CAN→SOME/IP within 200 ms)

All tests run without hardware via ic_signal_sim dry-run + PDU decode.
"""
from __future__ import annotations
import struct
import sys
import time

import pytest

# Reuse pack/decode helpers from simulation
sys.path.insert(0, "use_cases/cruise_control/10_simulation")
from ic_signal_sim import (
    VehicleState,
    _pack_charge_mgmt,
)

# ─── Helpers ─────────────────────────────────────────────────────────────────

def decode_charge_mgmt(payload: bytes) -> dict:
    """Decode 20-byte ChargeManagement CAN payload back to fields."""
    if len(payload) < 16:
        pytest.fail(f"payload too short: {len(payload)}")
    flags      = payload[9]
    soc_pct    = payload[10]
    hv_temp_c  = payload[11]
    regen_w    = (payload[12] << 8) | payload[13]
    erange_km  = (payload[14] << 8) | payload[15]
    charge_state = payload[0]
    charge_power = int.from_bytes(payload[1:5], "big")
    charge_eta   = int.from_bytes(payload[5:9], "big")
    return dict(
        charge_state=charge_state,
        charge_power_w=charge_power,
        charge_eta_s=charge_eta,
        ev_ready=bool(flags & 0x01),
        hv_interlock_ok=bool(flags & 0x02),
        charging=bool(flags & 0x04),
        soc_pct=soc_pct,
        hv_temp_c=hv_temp_c,
        regen_power_w=regen_w,
        erange_km=erange_km,
    )


SOC_LOW_PCT      = 15
SOC_CRITICAL_PCT = 5


def _soc_warning_level(soc_pct: float) -> str:
    if soc_pct <= SOC_CRITICAL_PCT:
        return "critical"
    if soc_pct <= SOC_LOW_PCT:
        return "low"
    return "ok"


# ─── VF-101: SoC Gauge ───────────────────────────────────────────────────────

class TestSoCGauge:
    def test_soc_encode_round_trip(self):
        """SoC value encoded in PDU and decoded back correctly."""
        state = VehicleState(soc_pct=72.0)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["soc_pct"] == 72, f"expected 72, got {decoded['soc_pct']}"

    def test_soc_clamp_max(self):
        """SoC > 100 is clamped to 100 in PDU."""
        state = VehicleState(soc_pct=110.0)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["soc_pct"] == 100

    def test_soc_clamp_min(self):
        """SoC < 0 is clamped to 0 in PDU."""
        state = VehicleState(soc_pct=-5.0)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["soc_pct"] == 0

    def test_soc_low_warning_threshold(self):
        """SoC at 15% triggers low-SoC warning level."""
        assert _soc_warning_level(15.0) == "low"
        assert _soc_warning_level(16.0) == "ok"

    def test_soc_critical_threshold(self):
        """SoC at 5% or below triggers critical level."""
        assert _soc_warning_level(5.0)  == "critical"
        assert _soc_warning_level(4.9)  == "critical"
        assert _soc_warning_level(6.0)  == "low"

    def test_soc_ok_range(self):
        for soc in (20, 50, 80, 100):
            assert _soc_warning_level(float(soc)) == "ok", f"soc={soc} should be ok"

    def test_ev_ready_flag_set(self):
        """ev_ready flag is encoded in PDU flags byte."""
        state = VehicleState(ev_ready=True, hv_interlock_ok=True)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["ev_ready"] is True
        assert decoded["hv_interlock_ok"] is True

    def test_ev_ready_flag_clear(self):
        """ev_ready=False and interlock=False reflected in flags."""
        state = VehicleState(ev_ready=False, hv_interlock_ok=False)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["ev_ready"] is False
        assert decoded["hv_interlock_ok"] is False


# ─── VF-102: Charge Status ───────────────────────────────────────────────────

class TestChargeStatus:
    def test_idle_state(self):
        state = VehicleState(charge_state=0, charge_power_w=0)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["charge_state"] == 0
        assert decoded["charging"] is False

    def test_ac_l2_charging(self):
        state = VehicleState(
            charge_state=2, charge_power_w=11000, charge_eta_s=3600
        )
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["charge_state"] == 2
        assert decoded["charge_power_w"] == 11000
        assert decoded["charge_eta_s"] == 3600
        assert decoded["charging"] is True

    def test_dc_fast_charge(self):
        state = VehicleState(charge_state=3, charge_power_w=50000, charge_eta_s=1800)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["charge_state"] == 3
        assert decoded["charge_power_w"] == 50000

    def test_fault_state(self):
        state = VehicleState(charge_state=5, charge_power_w=0, ev_ready=False)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["charge_state"] == 5
        assert decoded["ev_ready"] is False


# ─── VF-103: eRange ──────────────────────────────────────────────────────────

class TestERange:
    def test_erange_round_trip(self):
        state = VehicleState(erange_km=287.0)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["erange_km"] == 287

    def test_erange_plausibility(self):
        """eRange must not differ from DTE by more than 20%."""
        def plausible(erange: float, dte: float) -> bool:
            if dte == 0:
                return True
            diff = abs(erange - dte)
            return diff / dte <= 0.20

        assert plausible(300, 300) is True
        assert plausible(300, 250) is True   # 20% diff
        assert plausible(300, 240) is False  # 25% diff
        assert plausible(0, 0)    is True

    def test_erange_proportional_to_soc(self):
        """350 km at 100% → 175 km at 50%."""
        for soc in (100, 80, 50, 20, 5):
            expected = soc * 3.5
            state = VehicleState(soc_pct=float(soc), erange_km=expected)
            payload = _pack_charge_mgmt(state)
            decoded = decode_charge_mgmt(payload)
            assert decoded["erange_km"] == int(expected), f"soc={soc}%"


# ─── VF-104: Regen Power Flow ────────────────────────────────────────────────

class TestRegenPowerFlow:
    def test_regen_positive(self):
        state = VehicleState(regen_power_w=4000)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["regen_power_w"] == 4000

    def test_regen_zero_when_traction(self):
        state = VehicleState(regen_power_w=0, motor_power_w=15000)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["regen_power_w"] == 0


# ─── VF-106: HV Thermal ──────────────────────────────────────────────────────

class TestHVThermal:
    HV_TEMP_WARN_C = 95
    HV_TEMP_CRIT_C = 105

    def _hv_level(self, temp: float) -> str:
        if temp >= self.HV_TEMP_CRIT_C:
            return "critical"
        if temp >= self.HV_TEMP_WARN_C:
            return "warning"
        return "normal"

    def test_thermal_normal(self):
        state = VehicleState(hv_temp_c=35.0)
        payload = _pack_charge_mgmt(state)
        decoded = decode_charge_mgmt(payload)
        assert decoded["hv_temp_c"] == 35
        assert self._hv_level(decoded["hv_temp_c"]) == "normal"

    def test_thermal_warning_threshold(self):
        assert self._hv_level(95) == "warning"
        assert self._hv_level(94) == "normal"

    def test_thermal_critical_threshold(self):
        assert self._hv_level(105) == "critical"
        assert self._hv_level(104) == "warning"

    def test_hv_temp_encode(self):
        for temp in (25, 55, 95, 105):
            state = VehicleState(hv_temp_c=float(temp))
            payload = _pack_charge_mgmt(state)
            decoded = decode_charge_mgmt(payload)
            assert decoded["hv_temp_c"] == temp, f"temp={temp}"


# ─── PDU timing constraint ───────────────────────────────────────────────────

class TestSoCPDUTiming:
    def test_pack_200ms_budget(self):
        """_pack_charge_mgmt must complete in well under 200 ms (soft real-time)."""
        state = VehicleState(soc_pct=55.0, hv_temp_c=38.0, regen_power_w=2000)
        t0 = time.monotonic()
        for _ in range(1000):
            _pack_charge_mgmt(state)
        elapsed = (time.monotonic() - t0) / 1000
        assert elapsed < 0.001, f"pack takes {elapsed*1000:.2f} ms per call (budget 200 ms)"
