#include "InstrumentCluster.h"
#include "Rte_IC_Renderer.h"
#include <stdio.h>

static const char *s_state_names[] = {
    "INACTIVE", "ACTIVE", "OVERRIDE", "FAULT", "RESUME"
};

static uint8 s_prev_state = 0xFFu;  /* force first render */

void InstrumentCluster_Init(void)
{
    s_prev_state = 0xFFu;
}

void InstrumentCluster_Run(void)
{
    CcState_T cc_state;
    uint8     set_speed, actual_enc, warning;
    /* SW-IC-001: IC_Display read every 20 ms (task_20ms); SW-IC-002: actual speed read in the same cycle */
    Rte_IC_Renderer_Read_RPort_IC_Display_IC_CC_State(&cc_state);
    Rte_IC_Renderer_Read_RPort_IC_Display_IC_SetSpeed(&set_speed);
    Rte_IC_Renderer_Read_RPort_IC_Display_IC_ActualSpeed(&actual_enc);
    Rte_IC_Renderer_Read_RPort_IC_Display_IC_Warning(&warning);

    float32 actual_kmh = (float32)actual_enc * 0.5f;

    /* Only re-render on state change or periodically (20 ms is fine always) */
    const char *state_str = (cc_state < 5u) ? s_state_names[cc_state] : "UNKNOWN";

    /* SW-IC-003: CC state text; SW-IC-004: set and actual speed numerically; SW-IC-005: structured
     * ASCII-art frame on the UART/stdout stream */
    /* ── ASCII instrument cluster display ──────────────────────────────── */
    printf("\033[2J\033[H");   /* clear terminal */
    printf("╔══════════════════════════════════════╗\n");
    printf("║   VIRTUAL INSTRUMENT CLUSTER         ║\n");
    printf("╠══════════════════════════════════════╣\n");
    printf("║  Actual Speed : %5.1f km/h           ║\n", (double)actual_kmh);
    printf("╠══════════════════════════════════════╣\n");
    printf("║  CRUISE CONTROL                      ║\n");
    printf("║  State        : %-10s            ║\n", state_str);
    if (cc_state == CC_STATE_ACTIVE || cc_state == CC_STATE_RESUME) {
        printf("║  Set Speed    : %3u km/h              ║\n", set_speed);
    } else {
        printf("║  Set Speed    :  ---                  ║\n");
    }
    if (warning > 0u) {
        printf("║  ⚠ WARNING    : Level %u               ║\n", warning);
    } else {
        printf("║                                      ║\n");
    }
    printf("╚══════════════════════════════════════╝\n");
    fflush(stdout);

    s_prev_state = cc_state;
}
