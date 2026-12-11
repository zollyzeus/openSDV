#include "HeadUnit.h"
#include "Rte_HU_CC_Interface.h"

/*
 * SW-HU-003: the command script lives in a memory table (s_script below), not in a live HMI.
 * SW-HU-002: the table exercises SET, ACCEL (+5), DECEL (-5) and CANCEL; RESUME is a defined command
 * (CC_HMI_RESUME) handled by the CC SWC but not scripted here.
 * HMI script: a time-based sequence of commands injected by the simulation.
 * Each entry fires at the specified tick (100 ms resolution).
 */
typedef struct {
    uint32    tick;         /* fire at this 100ms tick */
    CcHmiCmd_T cmd;
    uint8      speed;       /* only relevant for SET */
} HmiEvent_T;

/* Scenario: set CC at t=5s (tick 50), accel at t=10s, decel at t=12s, cancel at t=18s */
static const HmiEvent_T s_script[] = {
    { 50u,  CC_HMI_SET,    80u },
    { 100u, CC_HMI_ACCEL,  0u  },
    { 120u, CC_HMI_DECEL,  0u  },
    { 180u, CC_HMI_CANCEL, 0u  },
};
#define SCRIPT_LEN  (sizeof(s_script) / sizeof(s_script[0]))

static uint32 s_tick = 0u;
static uint32 s_next_event = 0u;

void HeadUnit_Init(void)
{
    s_tick        = 0u;
    s_next_event  = 0u;
    Rte_HU_CC_Interface_Write_PPort_CC_HMI_CC_HMI_Command(CC_HMI_NOP);
    Rte_HU_CC_Interface_Write_PPort_CC_HMI_CC_HMI_SetSpeed(0u);
}

void HeadUnit_Run(void)
{
    s_tick++;

    /* Clear previous command each tick (edge detection in CC) */
    /* Only assert command for one tick, then revert to NOP */
    /* SW-HU-001: publish CC_HMI on a (scripted) button-press event */
    if (s_next_event < SCRIPT_LEN && s_tick == s_script[s_next_event].tick) {
        Rte_HU_CC_Interface_Write_PPort_CC_HMI_CC_HMI_Command(s_script[s_next_event].cmd);
        Rte_HU_CC_Interface_Write_PPort_CC_HMI_CC_HMI_SetSpeed(s_script[s_next_event].speed);
        s_next_event++;
    } else {
        /* Revert to NOP so CC edge-detect fires only on change */
        Rte_HU_CC_Interface_Write_PPort_CC_HMI_CC_HMI_Command(CC_HMI_NOP);
    }
}
