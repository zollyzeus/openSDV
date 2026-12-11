/* Traceability: IC_SWC_Composition.arxml::V2X_SWC_IB::RE_V2X_Fast_20ms, RE_V2X_ECall_Handler
 * Requirements: ic_vf_requirements_extended.csv VFs: VF-116..VF-118 (V2X_SWC)
 * Step 3 of pipeline: use_cases/cruise_control/tools/02_generate_mbd.py
 */
/**
 * V2X_SWC.c — AUTOSAR Application SWC: V2X / C-V2X Communication Display
 *
 * VF-116  eCall           ASIL-B  EU Reg 2015/758 mandatory automatic eCall
 * VF-117  GLOSA           ASIL-A  Green Light Optimal Speed Advisory
 * VF-118  Road Hazard IMA ASIL-A  In-road hazard Intelligent Message Alerting
 *
 * Runnables:
 *   RE_V2X_Fast_20ms     — 20 ms: GLOSA needle, hazard icon, eCall banner
 *   RE_V2X_ECall_Handler — event-driven: triggered on eCall SOME/IP method call
 *
 * Input:  SOME/IP 0x010C V2X_Service (via Com abstraction)
 * Output: IC_Display zone APIs + ChimeSWC chime request port
 */

#include "Rte_V2X_SWC.h"
#include "IC_Types.h"
#include "IC_Display.h"

/* eCall state machine */
typedef enum {
    ECALL_STATE_IDLE       = 0,
    ECALL_STATE_TRIGGERED  = 1,   /* automatic crash detection or manual */
    ECALL_STATE_MSD_TX     = 2,   /* Minimum Set of Data transmitting */
    ECALL_STATE_PSAP_CONN  = 3,   /* voice call to PSAP established */
    ECALL_STATE_COMPLETE   = 4,
    ECALL_STATE_CANCELLED  = 5,
} ECall_State_t;

/* GLOSA display thresholds */
#define GLOSA_SPEED_DELTA_HIGH_KMH  10U  /* >10 km/h advisory diff → strong guidance */
#define GLOSA_TTL_URGENT_S           3U  /* ≤3 s to phase change → urgent indicator */

/* Road hazard TTL: event stays on display until TTL expires */
#define HAZARD_DISPLAY_TTL_TICKS   100U  /* 100 × 20 ms = 2 s */

/* Chime requests */
#define CHIME_ECALL          10U
#define CHIME_V2X_HAZARD     11U

static uint8 s_state = 0U;  /* STATE_IDLE — added by conformance check */

/* Module state */
static ECall_State_t  s_ecall_state       = ECALL_STATE_IDLE;
static uint16         s_ecall_banner_tick = 0U;
static uint8          s_glosa_speed_kmh   = 0U;
static uint8          s_glosa_ttl_s       = 0U;
static uint8          s_hazard_type       = 0U;
static uint16         s_hazard_disp_tick  = 0U;
static uint8          s_chime_req         = 0U;

/* ── 20 ms fast runnable ─────────────────────────────────────────────────── */
FUNC(void, V2X_SWC_CODE) RE_V2X_Fast_20ms(void)
{
    s_chime_req = 0U;

    /* ── GLOSA (VF-117) ── */
    uint8 glosa_flags = 0U, glosa_spd = 0U, glosa_ttl = 0U;
    if (Rte_Read_RpGlosa_Active(&glosa_flags) == RTE_E_OK && (glosa_flags & 0x01U))
    {
        (void)Rte_Read_RpGlosa_AdvisorySpeed_kmh(&glosa_spd);
        (void)Rte_Read_RpGlosa_TTL_s(&glosa_ttl);
        s_glosa_speed_kmh = glosa_spd;
        s_glosa_ttl_s     = glosa_ttl;

        IC_Display_SetGLOSA(s_glosa_speed_kmh,
                            (s_glosa_ttl_s <= GLOSA_TTL_URGENT_S));
    }
    else
    {
        IC_Display_SetGLOSA(0U, FALSE);
        s_glosa_speed_kmh = 0U;
    }

    /* ── Road Hazard IMA (VF-118) ── */
    uint8 hazard_flags = 0U, hazard_type = 0U;
    if (Rte_Read_RpHazard_Active(&hazard_flags) == RTE_E_OK && (hazard_flags & 0x01U))
    {
        (void)Rte_Read_RpHazard_Type(&hazard_type);
        if (hazard_type != s_hazard_type || s_hazard_disp_tick == 0U)
        {
            s_hazard_type     = hazard_type;
            s_hazard_disp_tick = HAZARD_DISPLAY_TTL_TICKS;
            s_chime_req = CHIME_V2X_HAZARD;
        }
    }

    if (s_hazard_disp_tick > 0U)
    {
        IC_Display_SetHazardIcon(s_hazard_type, TRUE);
        s_hazard_disp_tick--;
    }
    else
    {
        IC_Display_SetHazardIcon(0U, FALSE);
    }

    /* ── eCall display ── */
    if (s_ecall_state >= ECALL_STATE_TRIGGERED)
    {
        IC_Display_SetECallBanner(s_ecall_state);
        s_ecall_banner_tick++;
    }

    /* Publish chime request */
    (void)Rte_Write_PpV2X_ChimeReq_ChimeType(s_chime_req);
}

/* ── eCall event handler (triggered by SOME/IP method call 0x010C/0x0001) ── */
FUNC(void, V2X_SWC_CODE) RE_V2X_ECall_Handler(void)
{
    uint8 trigger_src = 0U;   /* 0=automatic, 1=manual button */
    (void)Rte_Read_RpECall_TriggerSrc(&trigger_src);

    if (s_ecall_state == ECALL_STATE_IDLE)
    {
        s_ecall_state       = ECALL_STATE_TRIGGERED;
        s_ecall_banner_tick = 0U;
        s_chime_req         = CHIME_ECALL;

        /* Write to NvM for post-crash data preservation (VF-078) */
        (void)Rte_Call_RpNvM_ECallLog_WriteBlock(trigger_src);
    }
}

/* Cancel eCall (operator or driver presses cancel within 10 s automatic override) */
FUNC(void, V2X_SWC_CODE) RE_V2X_ECall_Cancel(void)
{
    if (s_ecall_state == ECALL_STATE_TRIGGERED)
    {
        s_ecall_state = ECALL_STATE_CANCELLED;
        IC_Display_SetECallBanner(ECALL_STATE_CANCELLED);
    }
}

/* Called by Com/SOMEIP-TP when PSAP connection confirmed */
FUNC(void, V2X_SWC_CODE) RE_V2X_PSAP_Connected(void)
{
    if (s_ecall_state == ECALL_STATE_MSD_TX)
    {
        s_ecall_state = ECALL_STATE_PSAP_CONN;
    }
}
