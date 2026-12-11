/*
 * main.c — CruiseControl ECU binary for QEMU's KIT_AURIX_TC277_TRB (AURIX TriCore TC277).
 *
 * This board model has no UART or any other peripheral — QEMU's tc27x SoC maps only RAM/Flash
 * and the CPU (confirmed against both the upstream QEMU source and `info qtree` on the real
 * installed qemu-system-tricore binary). So unlike the ARM926/versatilepb CruiseControl vECU
 * (09_vecu/cc_vecu), there is no UART text protocol to bridge here. Instead the host drives this
 * binary the same way opensdv/targets/vecu.py already drives other QEMU/MCU targets: over
 * GDB-RSP, reading and writing g_can_bus directly in guest memory while the CPU runs free. See
 * run_cc_vecu_tricore.py for the host-side bridge.
 *
 * g_field_offsets below is a self-describing layout table: rather than the host hardcoding
 * CanComBuffer_T's field byte offsets (which depend on the TriCore ABI's struct padding/
 * alignment rules), the compiler computes them as constants here and the host reads this table
 * once at startup. The field order matches Can_Com.h's CanComBuffer_T exactly.
 */
#include "CruiseControl.h"
#include "Can_Com.h"

#define FIELD_OFFSET(field) ((unsigned int)((char *)&g_can_bus.field - (char *)&g_can_bus))

const unsigned int g_field_offsets[13] = {
    FIELD_OFFSET(vehicle_speed),    /* 0:  uint16 */
    FIELD_OFFSET(brake_pedal),      /* 1:  uint8  */
    FIELD_OFFSET(cc_active),        /* 2:  uint8  */
    FIELD_OFFSET(cc_set_speed),     /* 3:  uint8  */
    FIELD_OFFSET(cc_state),         /* 4:  uint8  */
    FIELD_OFFSET(cc_warning),       /* 5:  uint8  */
    FIELD_OFFSET(hmi_command),      /* 6:  uint8  */
    FIELD_OFFSET(hmi_set_speed),    /* 7:  uint8  */
    FIELD_OFFSET(actual_speed),     /* 8:  uint16 */
    FIELD_OFFSET(ic_cc_state),      /* 9:  uint8  */
    FIELD_OFFSET(ic_set_speed),     /* 10: uint8  */
    FIELD_OFFSET(ic_actual_speed),  /* 11: uint8  */
    FIELD_OFFSET(ic_warning),       /* 12: uint8  */
};

/* A free-running counter the host polls (via GDB-RSP) to know a tick actually happened, the
 * same role last_beat_at plays for opensdv.core.rtsched tasks registered with no application
 * callback (see opensdv/core/rtsched.py's mark_beat). */
volatile unsigned int g_tick_count = 0;

int main(void)
{
    CanCom_Init();
    CruiseControl_Init();

    for (;;) {
        CruiseControl_Run();
        g_tick_count++;
        for (volatile int i = 0; i < 2000; i++) { }
    }
    return 0;
}
