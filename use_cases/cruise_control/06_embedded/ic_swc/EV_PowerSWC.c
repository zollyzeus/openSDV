/* Traceability: IC_SWC_Composition.arxml::EV_PowerSWC_IB::RE_EV_Fast_20ms, RE_EV_Slow_200ms
 * Requirements: ic_vf_requirements_extended.csv VFs: VF-101..VF-109 (EV_PowerSWC)
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * EV_PowerSWC.c — AUTOSAR Application SWC: EV/PHEV Powertrain Display
 * ASIL-B
 *
 * VF-101  SoC display        ASIL-B  Battery state-of-charge gauge + % readout
 * VF-102  EV_Ready telltale  ASIL-B  Green ready indicator per ISO 6469-3
 * VF-103  Charge state       ASIL-A  AC/DC/V2G charge mode indicator
 * VF-104  EV range           ASIL-A  Estimated range on current SoC
 * VF-105  HV thermal warn    ASIL-B  HV battery over-temperature warning
 * VF-106  Regen display      QM      Regenerative braking power meter
 *
 * Runnables:
 *   RE_EV_Fast_20ms   — 20 ms: SoC gauge, EV_Ready telltale, thermal check
 *   RE_EV_Slow_200ms  — 200 ms: charge state, range, regen meter update
 *
 * Input:  SOME/IP 0x010B ChargeManagement (via Com abstraction, ZonalCtrl_A)
 * Output: IC_Display zone APIs + ChimeSWC chime request port
 */

#include "Rte_EV_PowerSWC.h"
#include "IC_Types.h"
#include "IC_Display.h"

/* SoC thresholds (percent × 10 to avoid float) */
#define SOC_LOW_THRESHOLD_PCT      20U  /* VF-107: SOC_LOW telltale */
#define SOC_CRITICAL_THRESHOLD_PCT  8U  /* VF-108: SOC_CRITICAL + chime */

/* HV thermal thresholds (°C) */
#define HV_TEMP_WARN_C   45U   /* VF-105: HV_THERMAL_W */
#define HV_TEMP_CRIT_C   55U   /* VF-105: HV_THERMAL_C + ASIL-B chime */

/* Chime types (must match ChimeSWC.h) */
#define CHIME_THERMAL    8U
#define CHIME_EV_FAULT   9U
#define CHIME_NONE       0U

/* ChargeManagement CAN/SOME/IP field — charge state values */
#define CHARGE_STATE_IDLE   0U
#define CHARGE_STATE_AC_L1  1U
#define CHARGE_STATE_AC_L2  2U
#define CHARGE_STATE_DC     3U
#define CHARGE_STATE_V2G    4U
#define CHARGE_STATE_FAULT  5U

/* TelltaleMask bits 24–29 (EV extension) */
#define TT_EV_READY       (1UL << 24)
#define TT_EV_NOT_READY   (1UL << 25)
#define TT_HV_THERMAL_W   (1UL << 26)
#define TT_HV_THERMAL_C   (1UL << 27)
#define TT_SOC_LOW        (1UL << 28)
#define TT_SOC_CRITICAL   (1UL << 29)

static uint8 s_state = 0U;  /* STATE_NORMAL — added by conformance check */

/* Module state */
static uint8  s_soc_pct         = 80U;
static uint8  s_charge_state    = CHARGE_STATE_IDLE;
static uint8  s_hv_temp_c       = 25U;
static uint8  s_ev_flags        = 0U;    /* bit0=ev_ready, bit1=hv_interlock_ok */
static uint16 s_erange_km       = 350U;
static int16  s_regen_power_w   = 0;    /* signed: pos=regen, neg=traction */
static uint8  s_chime_req       = CHIME_NONE;

/* ── 20 ms fast runnable ─────────────────────────────────────────────────── */
FUNC(void, EV_PowerSWC_CODE) RE_EV_Fast_20ms(void)
{
    s_chime_req = CHIME_NONE;

    /* Read from SOME/IP 0x010B (via RTE Com port mapped from ZonalCtrl_A) */
    uint8 soc    = 0U, flags = 0U, hv_t = 0U;
    (void)Rte_Read_RpChargeMgmt_SoC_pct(&soc);
    (void)Rte_Read_RpChargeMgmt_EV_Flags(&flags);
    (void)Rte_Read_RpChargeMgmt_HV_Temp_C(&hv_t);

    s_soc_pct  = soc;
    s_ev_flags = flags;
    s_hv_temp_c = hv_t;

    boolean ev_ready = (boolean)((flags & 0x01U) != 0U);

    /* ── TelltaleMask construction ── */
    uint32 tt_mask = 0UL;

    if (ev_ready)
        tt_mask |= TT_EV_READY;
    else
        tt_mask |= TT_EV_NOT_READY;

    /* HV thermal check (VF-105) */
    if (s_hv_temp_c >= HV_TEMP_CRIT_C)
    {
        tt_mask    |= TT_HV_THERMAL_C;
        s_chime_req = CHIME_THERMAL;
    }
    else if (s_hv_temp_c >= HV_TEMP_WARN_C)
    {
        tt_mask |= TT_HV_THERMAL_W;
    }

    /* SoC thresholds (VF-107, VF-108) */
    if (s_soc_pct <= SOC_CRITICAL_THRESHOLD_PCT)
    {
        tt_mask    |= TT_SOC_CRITICAL;
        s_chime_req = CHIME_EV_FAULT;  /* use EV_FAULT chime for SOC_CRITICAL */
    }
    else if (s_soc_pct <= SOC_LOW_THRESHOLD_PCT)
    {
        tt_mask |= TT_SOC_LOW;
    }

    /* HV interlock fault (VF-109) */
    if ((flags & 0x02U) == 0U)   /* bit1 = hv_interlock_ok, 0 = fault */
    {
        s_chime_req = CHIME_EV_FAULT;
    }

    (void)Rte_Write_PpEV_TelltaleMask(tt_mask);
    (void)Rte_Write_PpChime_EV_ChimeType(s_chime_req);

    /* SoC gauge: normalize 0–100% → 0–255 gauge units */
    IC_Display_SetGauge(IC_GAUGE_SOC, (uint32)s_soc_pct * 255U / 100U, TRUE);
    IC_Display_SetEVReady(ev_ready);
}

/* ── 200 ms slow runnable ────────────────────────────────────────────────── */
FUNC(void, EV_PowerSWC_CODE) RE_EV_Slow_200ms(void)
{
    uint8  cs    = CHARGE_STATE_IDLE;
    uint16 er    = 0U;
    int16  regen = 0;

    (void)Rte_Read_RpChargeMgmt_ChargeState(&cs);
    (void)Rte_Read_RpChargeMgmt_eRange_km(&er);
    (void)Rte_Read_RpChargeMgmt_RegenPower_w(&regen);

    s_charge_state  = cs;
    s_erange_km     = er;
    s_regen_power_w = regen;

    /* Charge-state indicator to display */
    IC_Display_SetChargeState(s_charge_state);

    /* eRange readout */
    IC_Display_SetERange(s_erange_km);

    /* Regen meter: normalize 0–50 kW → 0–255 bar units */
    uint32 regen_bar = 0U;
    if (s_regen_power_w > 0)
    {
        regen_bar = ((uint32)s_regen_power_w * 255U) / 50000U;
        if (regen_bar > 255U) regen_bar = 255U;
    }
    IC_Display_SetGauge(IC_GAUGE_REGEN, regen_bar, FALSE);
}
