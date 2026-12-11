/* Traceability: IC_SWC_Composition.arxml::GaugeSWC_IB::RE_GaugeSWC_10ms
 * Requirements: ic_vf_requirements_extended.csv VFs: VF-002, VF-003, VF-004
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * GaugeSWC.c — AUTOSAR Application SWC: Instrument Cluster Gauge Rendering
 * VF-001 Speedometer, VF-002 Tachometer, VF-003 Fuel Gauge,
 * VF-004 Coolant Temp, VF-101 SoC Gauge, VF-104 Regen Power Bar
 * ASIL: QM (display rendering — safety inputs validated upstream)
 *
 * Runnables:
 *   RE_Gauge_Update_10ms — read all gauge values, drive IC_Display sweep API
 *
 * Input ports: RpSpeed_Display, RpEV_Gauges
 * Output: IC_Display_SetGauge() HAL calls
 */

#include "Rte_GaugeSWC.h"
#include "IC_Types.h"
#include "IC_Display.h"

/* Gauge physical limits */
#define SPEEDO_MAX_KMH       260U
#define TACHO_MAX_RPM       8000U
#define FUEL_MAX_PCT         100U
#define COOLANT_MIN_C        (sint16)(-40)
#define COOLANT_MAX_C        (sint16)(130)
#define SOC_MAX_PCT          100U
#define REGEN_MAX_W          50000  /* signed range: -50 kW traction .. +50 kW regen */

/* Needle smoothing: blend factor × 256 (1/256 per tick = slow) */
#define SPEEDO_BLEND_SHIFT    3U    /* right-shift = divide by 8 each 10 ms */
#define TACHO_BLEND_SHIFT     4U

static uint8 s_state = 0U;  /* STATE_NORMAL — added by conformance check */

/* Module state */
static uint16 s_speedo_disp = 0U;
static uint16 s_tacho_disp  = 0U;

static boolean _in_range_u16(uint16 v, uint16 lo, uint16 hi)
{
    return (v >= lo && v <= hi);
}

FUNC(void, GaugeSWC_CODE) RE_Gauge_Update_10ms(void)
{
    /* ── Speedometer (VF-001) ── */
    uint16 spd_raw = 0U;
    if (Rte_Read_RpSpeed_kmh(&spd_raw) == RTE_E_OK)
    {
        uint16 clamped = (spd_raw > SPEEDO_MAX_KMH) ? SPEEDO_MAX_KMH : spd_raw;
        /* First-order filter to smooth needle */
        s_speedo_disp += (uint16)((int16)(clamped - s_speedo_disp) >> SPEEDO_BLEND_SHIFT);
    }
    IC_Display_SetGauge(IC_GAUGE_SPEEDO, (uint32)s_speedo_disp, TRUE);

    /* ── Tachometer (VF-002) ── */
    uint16 rpm_raw = 0U;
    if (Rte_Read_RpEngineRPM_025(&rpm_raw) == RTE_E_OK)
    {
        uint16 rpm_actual = (uint16)((uint32)rpm_raw * 25U / 100U); /* ×0.25 */
        uint16 clamped = (rpm_actual > TACHO_MAX_RPM) ? TACHO_MAX_RPM : rpm_actual;
        s_tacho_disp += (uint16)((int16)(clamped - s_tacho_disp) >> TACHO_BLEND_SHIFT);
    }
    IC_Display_SetGauge(IC_GAUGE_TACHO, (uint32)s_tacho_disp, TRUE);

    /* ── Fuel Gauge (VF-003) ── */
    uint8 fuel_pct = 0U;
    if (Rte_Read_RpFuel_pct(&fuel_pct) == RTE_E_OK)
    {
        IC_Display_SetGauge(IC_GAUGE_FUEL, (uint32)fuel_pct,
                            _in_range_u16(fuel_pct, 0U, FUEL_MAX_PCT));
    }

    /* ── Coolant Temp (VF-004) ── */
    sint16 coolant_c = 0;
    if (Rte_Read_RpCoolant_C(&coolant_c) == RTE_E_OK)
    {
        /* Normalize to 0–255 range for gauge driver */
        sint32 norm = ((sint32)coolant_c - COOLANT_MIN_C) * 255
                    / (COOLANT_MAX_C - COOLANT_MIN_C);
        if (norm < 0)   norm = 0;
        if (norm > 255) norm = 255;
        IC_Display_SetGauge(IC_GAUGE_COOLANT, (uint32)norm, TRUE);
    }

    /* ── SoC Gauge (VF-101) ── */
    uint8 soc_pct = 0U;
    if (Rte_Read_RpSoC_pct(&soc_pct) == RTE_E_OK)
    {
        IC_Display_SetGauge(IC_GAUGE_SOC, (uint32)soc_pct,
                            _in_range_u16(soc_pct, 0U, SOC_MAX_PCT));
    }

    /* ── Regen Power Bar (VF-104): signed offset around centre ── */
    sint16 regen_w = 0;
    if (Rte_Read_RpRegen_W(&regen_w) == RTE_E_OK)
    {
        /* Centre = 32768; positive = regen, negative = traction */
        uint32 bar_pos = (uint32)((sint32)32768 + (sint32)regen_w);
        IC_Display_SetGauge(IC_GAUGE_REGEN, bar_pos, TRUE);
    }
}
