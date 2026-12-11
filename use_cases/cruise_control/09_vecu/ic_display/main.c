/*
 * main.c — Instrument Cluster ECU application entry point.
 *
 * Bare-metal ARM Cortex-A15 for QEMU arm virt.  Uses the openSDV OSEK OS shim
 * (opensdv/osek/) and Virtual MCAL (opensdv/vmcal/) so the application layer
 * is structured exactly like a real AUTOSAR Classic CP target.
 *
 * Signal path selection (decided at startup, before StartOS):
 *   CAN path  (Phase B): kvaser_pci found on PCI bus →
 *       Task_Can (priority 4) drains SJA1000 RX FIFO + decodes DBC frames
 *       Task_Uart registered but no-ops when g_can_active=1
 *   UART path (fallback): kvaser_pci not found →
 *       Task_Uart (priority 3) parses UART text protocol from bridge
 *       Task_Can not registered
 *
 * Task schedule (CAN path):
 *   Task_Can    (priority 4, every  1 tick ≈ 1 ms) — decode CAN DBC frames
 *   Task_Uart   (priority 3, every  1 tick ≈ 1 ms) — no-op (g_can_active=1)
 *   Task_Render (priority 2, every 50 ticks ≈ 20 Hz)— render HMI frame
 *   Task_House  (priority 1, every 1000 ticks ≈ 1 s) — housekeeping
 */
#include "Os.h"
#include "Mcu.h"
#include "Uart_Mcal.h"
#include "Can_Mcal.h"
#include "Eth_Mcal.h"
#include "canvas.h"
#include "backend_ram.h"
#include "ramfb.h"
#include "pyqt_cluster_layout.h"
#include "ic_layout.h"
#include "signals.h"
#include <string.h>

/* ---- Forward declarations for task bodies (defined in tasks.c) ---- */
TASK(Task_Can);
TASK(Task_Eth);
TASK(Task_Uart);
TASK(Task_Render);
TASK(Task_House);

/* g_can_active and g_eth_active are defined in tasks.c */
extern int g_can_active;
extern int g_eth_active;

/* ---- Framebuffer layout ---- */
/* Front buffer: QEMU ramfb reads from here — never written mid-frame */
#define FB_BASE  0x47100000UL
#define FB_SIZE  ((size_t)(HMI_CLUSTER_WIDTH * HMI_CLUSTER_HEIGHT * 4))
/* Back buffer: all rendering goes here; flipped to front when complete */
static uint32_t s_back_buf[HMI_CLUSTER_WIDTH * HMI_CLUSTER_HEIGHT];

/* ---- Shared globals accessed by tasks.c ---- */
IcSignals g_signals = {
    .v_speed=0, .a_speed=0, .set_speed=0, .rpm=0,
    .cc_state=0, .brake=0, .pid_out=0,
    .hu_label="IDLE",
    .door_open=0, .fuel_low=0, .left_turn=0, .right_turn=0, .high_beam=0,
    .gear=-1,      /* -1 = auto (computed from speed/cc) */
    .tt_mask=0,
    .nav_mode=-1,  /* -1 = auto (from L/R signals) */
    .music_on=1,   /* show music player by default */
    .eco_on=1,     /* show ECO badge by default */
    .ambient_temp_c=26, /* default until CAN 0x252 arrives */
    .nav_distance_m=200,
    .dirty=0
};
HmiCanvas g_canvas;

int main(void)
{
    /* ---- MCAL init (AUTOSAR EcuM Mcu_Init sequence) ---- */
    Mcu_Init(NULL);
    Uart_Init();
    /* Try CAN — succeeds when QEMU was launched with kvaser_pci + can-host-socketcan */
    if (Can_Init(CAN_MODE_LISTEN_ONLY) == CAN_E_OK)
        g_can_active = 1;

    /* Try Ethernet — succeeds when QEMU was launched with rtl8139 + socket-mcast netdev */
    if (Eth_Init() == ETH_E_OK)
        g_eth_active = 1;

    /* ---- Hardware-specific: wire FRONT buffer to QEMU SDL window ---- */
    ramfb_init(FB_BASE, HMI_CLUSTER_WIDTH, HMI_CLUSTER_HEIGHT);

    /* Canvas renders into the BACK buffer; Task_Render flips to front. */
    g_canvas = hmi_ram_init((uintptr_t)s_back_buf,
                             HMI_CLUSTER_WIDTH, HMI_CLUSTER_HEIGHT, HMI_COL_BG);

    /* ---- Application init + initial frame ---- */
    ic_layout_init();
    ic_layout_render(&g_canvas, &g_signals);
    memcpy((void *)FB_BASE, s_back_buf, FB_SIZE);  /* show initial frame */

    /* ---- OSEK task / alarm registration ---- */
    if (g_eth_active) {
        /* Ethernet path: Task_Eth at priority 5 drains RTL8139 RX ring */
        TaskType t_eth = Os_AddTask(Os_TaskBody_Task_Eth, 5, /*autostart=*/0);
        Os_AddAlarm(t_eth, 10);  /* activate Task_Eth every 10 ticks (10 ms) */
    }
    if (g_can_active) {
        /* CAN path: Task_Can at priority 4 drains SJA1000; Task_Uart is no-op */
        TaskType t_can = Os_AddTask(Os_TaskBody_Task_Can, 4, /*autostart=*/0);
        Os_AddAlarm(t_can, 1);   /* activate Task_Can every 1 tick */
    }
    TaskType t_uart   = Os_AddTask(Os_TaskBody_Task_Uart,   3, /*autostart=*/0);
    TaskType t_render = Os_AddTask(Os_TaskBody_Task_Render, 2, /*autostart=*/0);
    TaskType t_house  = Os_AddTask(Os_TaskBody_Task_House,  1, /*autostart=*/0);

    Os_AddAlarm(t_uart,   1);    /* activate Task_Uart  every    1 tick  */
    Os_AddAlarm(t_render, 50);   /* activate Task_Render every  50 ticks */
    Os_AddAlarm(t_house,  1000); /* activate Task_House every 1000 ticks */

    /* ---- Hand off to OSEK — never returns ---- */
    StartOS(OSDEFAULTAPPMODE);
    return 0;
}
