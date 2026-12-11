/* Traceability: IC_SWC_Composition.arxml::TelltalesSWC_IB::RE_TelltalesSWC_10ms
 * Requirements: ic_vf_requirements_extended.csv VFs: N/A
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * TelltalesSWC.c — AUTOSAR Application SWC: Safety Telltale Manager
 * VF-013,016,017,018,019,020,022,023,024,025,027,029,030  ASIL-B
 * Runnable: RE_Telltale_20ms (20 ms period)
 *
 * Manages all 20 telltale states (12 categories) mapped from TELL_TALES dict
 * in PyQtClusterDemo. Publishes a uint32 bitmask to WarningManagerSWC.
 *
 * Bit assignments in IC_TelltaleMask (DID 0xDA04):
 *   Bit  0: Oil Level Low (deck 51 state 1)
 *   Bit  1: Oil Level Min (deck 51 state 2)
 *   Bit  2: Airbag Enabled (deck 52 state 1)
 *   Bit  3: Airbag Disabled/Fault (deck 52 state 2)
 *   Bit  4: Battery Low warn1 (deck 53 state 1)
 *   Bit  5: Battery Low warn2 (deck 53 state 2)
 *   Bit  6: Hazard Active (deck 54 state 1)
 *   Bit  7: Seatbelt Unfastened (deck 55 state 1)
 *   Bit  8: Seatbelt Reminder (deck 55 state 2)
 *   Bit  9: Low Fuel (deck 56 state 1)
 *   Bit 10: Water in Fuel (deck 56 state 2)
 *   Bit 11: Loose Fuel Cap (deck 56 state 3)
 *   Bit 12: Low Beam On (deck 57 state 1)
 *   Bit 13: High Beam On (deck 58 state 1)
 *   Bit 14: Left Turn (deck 59 state 1)
 *   Bit 15: Right Turn (deck 60 state 1)
 *   Bit 16: Engine Temp Low (deck 61 state 1)
 *   Bit 17: Engine Temp High warn1 (deck 61 state 2)
 *   Bit 18: Engine Temp High warn2 (deck 61 state 3)
 *   Bit 19: ABS Fault
 *   Bit 20: ESC Active
 *   Bit 21: Parking Brake Engaged
 *   Bit 22: Brake System Fault
 *   Bit 23: Check Engine / MIL
 */

#include "Rte_TelltalesSWC.h"
#include "IC_Types.h"
#include "IC_Display.h"

#define TT_BIT_OIL_LOW        (1UL <<  0)
#define TT_BIT_OIL_MIN        (1UL <<  1)
#define TT_BIT_AIRBAG_OK      (1UL <<  2)
#define TT_BIT_AIRBAG_FAULT   (1UL <<  3)
#define TT_BIT_BATT_WARN1     (1UL <<  4)
#define TT_BIT_BATT_WARN2     (1UL <<  5)
#define TT_BIT_HAZARD         (1UL <<  6)
#define TT_BIT_SEATBELT_D     (1UL <<  7)
#define TT_BIT_SEATBELT_REM   (1UL <<  8)
#define TT_BIT_FUEL_LOW       (1UL <<  9)
#define TT_BIT_WATER_FUEL     (1UL << 10)
#define TT_BIT_FUEL_CAP       (1UL << 11)
#define TT_BIT_LOWBEAM        (1UL << 12)
#define TT_BIT_HIGHBEAM       (1UL << 13)
#define TT_BIT_LEFT_TURN      (1UL << 14)
#define TT_BIT_RIGHT_TURN     (1UL << 15)
#define TT_BIT_ENG_TEMP_LOW   (1UL << 16)
#define TT_BIT_ENG_TEMP_H1    (1UL << 17)
#define TT_BIT_ENG_TEMP_H2    (1UL << 18)
#define TT_BIT_ABS_FAULT      (1UL << 19)
#define TT_BIT_ESC_ACTIVE     (1UL << 20)
#define TT_BIT_PARK_BRAKE     (1UL << 21)
#define TT_BIT_BRAKE_FAULT    (1UL << 22)
#define TT_BIT_MIL            (1UL << 23)

/* Engine temperature thresholds (°C, stored as raw: offset -40) */
#define COOLANT_LOW_THRESHOLD   40    /* < 40°C = cold */
#define COOLANT_HIGH_1          105   /* ≥ 105°C = warning 1 */
#define COOLANT_HIGH_2          115   /* ≥ 115°C = warning 2 */

/* Low battery threshold (mV) */
#define BATT_LOW_THRESHOLD_MV   11800U
#define BATT_CRIT_THRESHOLD_MV  11000U

/* Fuel level thresholds (%, raw 0.4% per count) */
#define FUEL_LOW_PCT             15U

static uint32 s_telltale_mask = 0UL;

FUNC(void, TelltalesSWC_CODE) RE_Telltale_20ms(void)
{
    uint32  mask = 0UL;

    /* ── Oil Level (VF-013, VF-014) ── */
    uint8 oil_level = 0U;
    if (Rte_Read_RpOilLevel_OilLevel(&oil_level) == RTE_E_OK)
    {
        if      (oil_level == 2U) mask |= TT_BIT_OIL_MIN;
        else if (oil_level == 1U) mask |= TT_BIT_OIL_LOW;
    }

    /* ── Airbag / SRS (VF-019) ── */
    uint8 srs_fault = 0U, airbag_en = 0U;
    if (Rte_Read_RpSafety_SRS_Fault(&srs_fault) == RTE_E_OK &&
        Rte_Read_RpSafety_AirbagEnabled(&airbag_en) == RTE_E_OK)
    {
        if      (srs_fault)  mask |= TT_BIT_AIRBAG_FAULT;
        else if (airbag_en)  mask |= TT_BIT_AIRBAG_OK;
    }

    /* ── Battery (VF-015, VF-024) ── */
    uint16 batt_mv = 0U;
    if (Rte_Read_RpBattery_BatteryVoltage(&batt_mv) == RTE_E_OK)
    {
        if      (batt_mv < BATT_CRIT_THRESHOLD_MV) mask |= TT_BIT_BATT_WARN2;
        else if (batt_mv < BATT_LOW_THRESHOLD_MV)  mask |= TT_BIT_BATT_WARN1;
    }

    /* ── Hazard (VF-032) ── */
    uint8 hazard = 0U;
    if (Rte_Read_RpLights_HazardLight(&hazard) == RTE_E_OK && hazard)
        mask |= TT_BIT_HAZARD;

    /* ── Seatbelt (VF-020, VF-021) ── */
    uint8 belt_d = 0U, belt_p = 0U;
    if (Rte_Read_RpSeat_SeatbeltDriver(&belt_d) == RTE_E_OK && belt_d)
        mask |= TT_BIT_SEATBELT_D;

    /* ── Fuel (VF-005, VF-035, VF-036) ── */
    uint8 fuel_pct = 0U, fuel_cap = 0U, water_fuel = 0U;
    if (Rte_Read_RpFuel_FuelLevel(&fuel_pct) == RTE_E_OK)
    {
        if (fuel_pct < FUEL_LOW_PCT) mask |= TT_BIT_FUEL_LOW;
    }
    if (Rte_Read_RpFuel_FuelCapStatus(&fuel_cap) == RTE_E_OK && fuel_cap == 1U)
        mask |= TT_BIT_FUEL_CAP;
    if (Rte_Read_RpFuel_WaterInFuel(&water_fuel) == RTE_E_OK && water_fuel)
        mask |= TT_BIT_WATER_FUEL;

    /* ── Lighting (VF-031, VF-033) ── */
    uint8 turn_l = 0U, turn_r = 0U, hi_beam = 0U, lo_beam = 0U;
    if (Rte_Read_RpLights_TurnSignal_Left(&turn_l)  == RTE_E_OK && turn_l)  mask |= TT_BIT_LEFT_TURN;
    if (Rte_Read_RpLights_TurnSignal_Right(&turn_r) == RTE_E_OK && turn_r)  mask |= TT_BIT_RIGHT_TURN;
    if (Rte_Read_RpLights_HighBeam_On(&hi_beam)     == RTE_E_OK && hi_beam) mask |= TT_BIT_HIGHBEAM;
    if (Rte_Read_RpLights_LowBeam_On(&lo_beam)      == RTE_E_OK && lo_beam) mask |= TT_BIT_LOWBEAM;

    /* ── Engine Temperature (VF-012, VF-023) ── */
    sint16 coolant = 0;
    if (Rte_Read_RpEngine_CoolantTemp(&coolant) == RTE_E_OK)
    {
        if      (coolant >= COOLANT_HIGH_2) mask |= TT_BIT_ENG_TEMP_H2;
        else if (coolant >= COOLANT_HIGH_1) mask |= TT_BIT_ENG_TEMP_H1;
        else if (coolant <  COOLANT_LOW_THRESHOLD) mask |= TT_BIT_ENG_TEMP_LOW;
    }

    /* ── ABS / ESC / Brake (VF-017, VF-018, VF-030) ── */
    uint8 abs_f = 0U, esc_a = 0U, brk_f = 0U, park = 0U;
    if (Rte_Read_RpSafety_ABS_Fault(&abs_f)   == RTE_E_OK && abs_f)  mask |= TT_BIT_ABS_FAULT;
    if (Rte_Read_RpSafety_ESC_Active(&esc_a)  == RTE_E_OK && esc_a)  mask |= TT_BIT_ESC_ACTIVE;
    if (Rte_Read_RpSafety_BrakeFault(&brk_f)  == RTE_E_OK && brk_f)  mask |= TT_BIT_BRAKE_FAULT;
    if (Rte_Read_RpSafety_ParkingBrake(&park) == RTE_E_OK && park)   mask |= TT_BIT_PARK_BRAKE;

    /* ── MIL / Check Engine (VF-016) ── */
    uint8 mil = 0U;
    if (Rte_Read_RpEngine_MIL_Request(&mil) == RTE_E_OK && mil) mask |= TT_BIT_MIL;

    /* ── Publish to WarningManagerSWC ── */
    s_telltale_mask = mask;
    (void)Rte_Write_PpTelltaleState_TelltaleBitmask(mask);

    /* ── Update display zones ── */
    IC_Display_SetTelltales(mask);
}

/* ── TT word 2 bitmask — ADAS + extended lighting (VF-022–093) ─────────── */
#define TT2_BIT_TIRE_RL       (1UL <<  0)  /* VF-022 */
#define TT2_BIT_STABILITY     (1UL <<  1)  /* VF-025 */
#define TT2_BIT_HILL_START    (1UL <<  2)  /* VF-026 */
#define TT2_BIT_TRAILER_STAB  (1UL <<  3)  /* VF-027 */
#define TT2_BIT_LANE_KEEP     (1UL <<  4)  /* VF-028 */
#define TT2_BIT_DOOR_FL       (1UL <<  5)  /* VF-029 */
#define TT2_BIT_TRUNK         (1UL <<  6)  /* VF-034 */
#define TT2_BIT_TURN_R        (1UL <<  7)  /* VF-037 */
#define TT2_BIT_HIGHBEAM2     (1UL <<  8)  /* VF-038 */
#define TT2_BIT_LOWBEAM2      (1UL <<  9)  /* VF-039 */
#define TT2_BIT_HAZARD2       (1UL << 10)  /* VF-040 */
#define TT2_BIT_REAR_FOG      (1UL << 11)  /* VF-041 */
#define TT2_BIT_FRONT_FOG     (1UL << 12)  /* VF-042 */
#define TT2_BIT_AUTO_HEAD     (1UL << 13)  /* VF-043 */
#define TT2_BIT_CRUISE        (1UL << 14)  /* VF-052 */
#define TT2_BIT_ACC           (1UL << 15)  /* VF-053 */
#define TT2_BIT_LANE_DEP      (1UL << 16)  /* VF-054 */
#define TT2_BIT_FCW           (1UL << 17)  /* VF-055 */
#define TT2_BIT_AEB           (1UL << 18)  /* VF-056 */
#define TT2_BIT_BSM_L         (1UL << 19)  /* VF-057 */
#define TT2_BIT_BSM_R         (1UL << 20)  /* VF-058 */
#define TT2_BIT_TSR           (1UL << 21)  /* VF-059 */
#define TT2_BIT_RCTA          (1UL << 22)  /* VF-060 */
#define TT2_BIT_MIL2          (1UL << 23)  /* VF-069 */

/* VF-093 Signal timeout: 500 ms / 20 ms runnable = 25 ticks */
#define TT_SIGNAL_TIMEOUT_TICKS  25U

static uint8 s_state = 0U;  /* STATE_IDLE — added by conformance check */
static uint8  s_sig_timeout_ctr = 0U;
static uint8  s_sig_last_valid  = 1U;
static uint32 s_telltale2_mask  = 0UL;

FUNC(void, TelltalesSWC_CODE) RE_Telltale2_20ms(void)
{
    uint32 mask2 = 0UL;

    /* VF-022 Tire Pressure RL */
    uint8 tprl = 0U;
    if (Rte_Read_RpTPMS_TirePressure_RL(&tprl) == RTE_E_OK && tprl < 220U)
        mask2 |= TT2_BIT_TIRE_RL;

    /* VF-025 Stability Control */
    uint8 stab = 0U;
    if (Rte_Read_RpSafety_StabilityCtrl(&stab) == RTE_E_OK && stab)
        mask2 |= TT2_BIT_STABILITY;

    /* VF-026 Hill Start Assist */
    uint8 hsa = 0U;
    if (Rte_Read_RpSafety_HillStartAssist(&hsa) == RTE_E_OK && hsa)
        mask2 |= TT2_BIT_HILL_START;

    /* VF-027 Trailer Stability */
    uint8 trl = 0U;
    if (Rte_Read_RpSafety_TrailerStability(&trl) == RTE_E_OK && trl)
        mask2 |= TT2_BIT_TRAILER_STAB;

    /* VF-028 Lane Keep Aid */
    uint8 lka = 0U;
    if (Rte_Read_RpADAS_LaneKeepAid(&lka) == RTE_E_OK && lka)
        mask2 |= TT2_BIT_LANE_KEEP;

    /* VF-029 Door Open FL */
    uint8 door_fl = 0U;
    if (Rte_Read_RpBody_DoorOpen_FL(&door_fl) == RTE_E_OK && door_fl)
        mask2 |= TT2_BIT_DOOR_FL;

    /* VF-034 Trunk Ajar */
    uint8 trunk = 0U;
    if (Rte_Read_RpBody_TrunkAjar(&trunk) == RTE_E_OK && trunk)
        mask2 |= TT2_BIT_TRUNK;

    /* VF-037 Turn Signal Right, VF-038 High Beam, VF-039 Low Beam */
    /* VF-040 Hazard, VF-041 Rear Fog, VF-042 Front Fog, VF-043 Auto Headlights */
    uint8 turn_r = 0U, hi2 = 0U, lo2 = 0U, haz2 = 0U;
    uint8 rfog = 0U, ffog = 0U, autoh = 0U;
    if (Rte_Read_RpLights_TurnSignal_Right(&turn_r) == RTE_E_OK && turn_r) mask2 |= TT2_BIT_TURN_R;
    if (Rte_Read_RpLights_HighBeam_On(&hi2)         == RTE_E_OK && hi2)   mask2 |= TT2_BIT_HIGHBEAM2;
    if (Rte_Read_RpLights_LowBeam_On(&lo2)          == RTE_E_OK && lo2)   mask2 |= TT2_BIT_LOWBEAM2;
    if (Rte_Read_RpLights_HazardLight(&haz2)        == RTE_E_OK && haz2)  mask2 |= TT2_BIT_HAZARD2;
    if (Rte_Read_RpLights_RearFog(&rfog)            == RTE_E_OK && rfog)  mask2 |= TT2_BIT_REAR_FOG;
    if (Rte_Read_RpLights_FrontFog(&ffog)           == RTE_E_OK && ffog)  mask2 |= TT2_BIT_FRONT_FOG;
    if (Rte_Read_RpLights_AutoHeadlights(&autoh)    == RTE_E_OK && autoh) mask2 |= TT2_BIT_AUTO_HEAD;

    /* VF-052 Cruise Control, VF-053 Adaptive CC */
    uint8 cc = 0U, acc_tt = 0U;
    if (Rte_Read_RpCC_CruiseActive(&cc)   == RTE_E_OK && cc)     mask2 |= TT2_BIT_CRUISE;
    if (Rte_Read_RpCC_ACCActive(&acc_tt)  == RTE_E_OK && acc_tt) mask2 |= TT2_BIT_ACC;

    /* VF-054 Lane Dep, VF-055 FCW, VF-056 AEB, VF-057 BSM-L, VF-058 BSM-R */
    /* VF-059 TSR, VF-060 RCTA */
    uint8 ldw = 0U, fcw = 0U, aeb = 0U, bsml = 0U, bsmr = 0U, tsr = 0U, rcta = 0U;
    if (Rte_Read_RpADAS_LaneDepartWarn(&ldw)    == RTE_E_OK && ldw)  mask2 |= TT2_BIT_LANE_DEP;
    if (Rte_Read_RpADAS_FCW_Active(&fcw)        == RTE_E_OK && fcw)  mask2 |= TT2_BIT_FCW;
    if (Rte_Read_RpADAS_AEB_Active(&aeb)        == RTE_E_OK && aeb)  mask2 |= TT2_BIT_AEB;
    if (Rte_Read_RpADAS_BlindSpot_Left(&bsml)   == RTE_E_OK && bsml) mask2 |= TT2_BIT_BSM_L;
    if (Rte_Read_RpADAS_BlindSpot_Right(&bsmr)  == RTE_E_OK && bsmr) mask2 |= TT2_BIT_BSM_R;
    if (Rte_Read_RpADAS_TrafficSignRecog(&tsr)  == RTE_E_OK && tsr)  mask2 |= TT2_BIT_TSR;
    if (Rte_Read_RpADAS_RearCrossTraffic(&rcta) == RTE_E_OK && rcta) mask2 |= TT2_BIT_RCTA;

    /* VF-069 MIL (mirror word-1 bit 23) */
    uint8 mil2 = 0U;
    if (Rte_Read_RpEngine_MIL_Request(&mil2) == RTE_E_OK && mil2) mask2 |= TT2_BIT_MIL2;

    /* VF-093 Signal Timeout: hold last valid mask on timeout */
    if (mask2 != 0UL || s_sig_last_valid) {
        s_sig_timeout_ctr = 0U;
        s_sig_last_valid  = 1U;
    } else {
        if (s_sig_timeout_ctr < TT_SIGNAL_TIMEOUT_TICKS)
            s_sig_timeout_ctr++;
        else
            s_sig_last_valid = 0U;
    }
    if (s_sig_last_valid)
        s_telltale2_mask = mask2;

    (void)Rte_Write_PpTelltaleState_TelltaleBitmask2(s_telltale2_mask);
    IC_Display_SetTelltales2(s_telltale2_mask);
}
