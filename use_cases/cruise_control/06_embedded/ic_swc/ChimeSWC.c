/* Traceability: IC_SWC_Composition.arxml::ChimeSWC_IB::RE_ChimeSWC_10ms
 * Requirements: ic_vf_requirements_extended.csv VFs: N/A
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * ChimeSWC.c — AUTOSAR Application SWC: Chime Arbitration
 * ASIL-A
 *
 * Arbitrates chime requests from three sources (priority high→low):
 *   PRIO-1  EV_PowerSWC  (thermal critical, EV fault)
 *   PRIO-2  V2X_SWC      (eCall, road hazard)
 *   PRIO-3  WarningMgr   (all other warnings)
 *
 * Prevents double-firing within a 500 ms lockout window.
 *
 * Runnable:
 *   RE_Chime_10ms — 10 ms, reads three chime request ports, arbitrates,
 *                    drives IC_Buzzer_Play(chime_type)
 */

#include "Rte_ChimeSWC.h"
#include "IC_Types.h"
#include "IC_Buzzer.h"

/* Chime type enum (must match IC_Buzzer.h) */
#define CHIME_NONE             0U
#define CHIME_SEATBELT         1U
#define CHIME_DOOR_OPEN        2U
#define CHIME_LOW_FUEL         3U
#define CHIME_SPEED_LIMIT      4U
#define CHIME_GENERIC_WARN     5U
#define CHIME_SAFETY_CRITICAL  6U
#define CHIME_PARKING          7U
#define CHIME_THERMAL          8U   /* EV_PowerSWC: HV battery thermal critical */
#define CHIME_EV_FAULT         9U   /* EV_PowerSWC: interlock / HV fault */
#define CHIME_ECALL           10U   /* V2X_SWC: eCall triggered */
#define CHIME_V2X_HAZARD      11U   /* V2X_SWC: road hazard ahead */

#define CHIME_LOCKOUT_TICKS   50U   /* 50 × 10 ms = 500 ms inter-chime lockout */

/* Priority table: higher index = lower priority */
static const uint8 CHIME_PRIORITY[] = {
    /* 0=NONE */ 0,
    /* 1-7 */ 3, 3, 3, 3, 3, 1, 3,
    /* 8=THERMAL */ 1,
    /* 9=EV_FAULT */ 1,
    /* 10=ECALL */ 2,
    /* 11=V2X_HAZARD */ 2,
};
#define CHIME_PRIO_TABLE_LEN  (sizeof(CHIME_PRIORITY) / sizeof(CHIME_PRIORITY[0]))

static uint8  s_active_chime   = CHIME_NONE;
static uint16 s_lockout_remain = 0U;

static uint8 _priority_of(uint8 chime)
{
    return (chime < (uint8)CHIME_PRIO_TABLE_LEN) ? CHIME_PRIORITY[chime] : 3U;
}

FUNC(void, ChimeSWC_CODE) RE_Chime_10ms(void)
{
    uint8 req_ev   = CHIME_NONE;
    uint8 req_v2x  = CHIME_NONE;
    uint8 req_warn = CHIME_NONE;

    (void)Rte_Read_RpChime_EV_ChimeType(&req_ev);
    (void)Rte_Read_RpChime_V2X_ChimeType(&req_v2x);
    (void)Rte_Read_RpChime_Warn_ChimeType(&req_warn);

    /* Tick down lockout */
    if (s_lockout_remain > 0U) s_lockout_remain--;

    /* Select highest-priority pending chime */
    uint8 winner = CHIME_NONE;
    uint8 candidates[3] = { req_ev, req_v2x, req_warn };
    uint8 best_prio = 0xFFU;

    for (uint8 i = 0U; i < 3U; i++)
    {
        if (candidates[i] != CHIME_NONE)
        {
            uint8 p = _priority_of(candidates[i]);
            if (p < best_prio)
            {
                best_prio = p;
                winner = candidates[i];
            }
        }
    }

    if (winner != CHIME_NONE && s_lockout_remain == 0U)
    {
        if (winner != s_active_chime || IC_Buzzer_IsIdle())
        {
            IC_Buzzer_Play(winner);
            s_active_chime   = winner;
            s_lockout_remain = CHIME_LOCKOUT_TICKS;
        }
    }

    if (winner == CHIME_NONE)
    {
        s_active_chime = CHIME_NONE;
    }

    /* Publish active chime type for diagnostics */
    (void)Rte_Write_PpActiveChime_ChimeType(s_active_chime);
}
