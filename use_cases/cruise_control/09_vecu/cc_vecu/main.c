/*
 * main.c — CruiseControl ECU bare-metal binary.
 *
 * Bare-metal ARM926EJ-S for QEMU versatilepb (headless, no framebuffer).
 * Runs the AUTOSAR Application-layer CruiseControl code unmodified.
 *
 * Signal path selection (decided at startup):
 *   CAN path  (Phase B-CC): kvaser_pci found on PCI bus →
 *       Drain SJA1000 RX FIFO via Cc_Can_Decode() → update g_can_bus
 *       CruiseControl_Run() → Cc_Can_EncodeCcCommand() + Cc_Can_EncodeIcDisplay() TX
 *       UART used only for debug printf
 *   UART path (fallback): kvaser_pci not found →
 *       Existing ASCII wire protocol (V:/B:/H:/T:/A: in, ACT:/SET:/ etc. out)
 *       Identical to the previous single-path implementation
 */
#include "uart.h"
#include "Can_Mcal.h"
#include "CruiseControl.h"
#include "Can_Com.h"
#include "cc_can.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ── State ─────────────────────────────────────────────────────────────── */
static int     g_can_active        = 0;
static float32 s_actual_speed_kmh  = 0.0f;

/* ── UART fallback helpers ─────────────────────────────────────────────── */
#define RX_BUF_LEN 128

static float field_float(const char *line, char key)
{
    char needle[3] = { key, ':', 0 };
    const char *p = strstr(line, needle);
    return p ? (float)atof(p + 2) : 0.0f;
}

static int field_int(const char *line, char key)
{
    char needle[3] = { key, ':', 0 };
    const char *p = strstr(line, needle);
    return p ? atoi(p + 2) : 0;
}

static void parse_line(const char *line)
{
    float v_kmh   = field_float(line, 'V');
    int   brake   = field_int(line, 'B');
    int   hmi_cmd = field_int(line, 'H');
    float hmi_spd = field_float(line, 'T');
    s_actual_speed_kmh = field_float(line, 'A');

    g_can_bus.vehicle_speed = (uint16)(v_kmh * 10.0f);
    g_can_bus.brake_pedal   = (uint8)(brake ? 1 : 0);
    g_can_bus.hmi_command   = (uint8)hmi_cmd;
    g_can_bus.hmi_set_speed = (uint8)hmi_spd;
    g_can_bus.actual_speed  = (uint16)(s_actual_speed_kmh * 10.0f);
}

static void emit_output(void)
{
    char buf[160];
    snprintf(buf, sizeof(buf),
             "ACT:%u SET:%u ST:%u WARN:%u ICST:%u ICSET:%u ICACT:%.2f ICWARN:%u\n",
             (unsigned)g_can_bus.cc_active,   (unsigned)g_can_bus.cc_set_speed,
             (unsigned)g_can_bus.cc_state,    (unsigned)g_can_bus.cc_warning,
             (unsigned)g_can_bus.ic_cc_state, (unsigned)g_can_bus.ic_set_speed,
             (double)s_actual_speed_kmh,      (unsigned)g_can_bus.ic_warning);
    uart_puts(buf);
}

/* ── CAN-path TX helper ─────────────────────────────────────────────────── */
static void can_tx_outputs(void)
{
    CanFrameType fr;
    Cc_Can_EncodeCcCommand(&fr);
    Can_Transmit(&fr);
    Cc_Can_EncodeIcDisplay(&fr, s_actual_speed_kmh);
    Can_Transmit(&fr);
}

/* ── Entry point ────────────────────────────────────────────────────────── */
int main(void)
{
    static char rx_buf[RX_BUF_LEN];
    int rx_pos = 0;

    uart_init();
    CanCom_Init();
    CruiseControl_Init();

    /* Try direct CAN — succeeds when QEMU has kvaser_pci + can-host-socketcan */
    if (Can_Init(CAN_MODE_NORMAL) == CAN_E_OK) {
        g_can_active = 1;
        uart_puts("CAN active\n");
    } else {
        uart_puts("CAN not found — UART fallback\n");
    }

    for (;;) {
        if (g_can_active) {
            /* ── CAN path: drain RX, run CC, TX results ───────────────── */
            CanFrameType fr;
            int got_frame = 0;
            while (Can_Receive(&fr) == CAN_E_OK) {
                /* Recover actual speed from ActualSpeed CAN frame (ID 201) */
                if (fr.id == 201u && fr.dlc >= 2u) {
                    uint16_t raw = (uint16_t)fr.data[0] | ((uint16_t)fr.data[1] << 8u);
                    s_actual_speed_kmh = (float)raw * 0.1f;
                }
                Cc_Can_Decode(&fr);
                got_frame = 1;
            }
            if (got_frame) {
                CruiseControl_Run();
                can_tx_outputs();
            }
        } else {
            /* ── UART fallback path ────────────────────────────────────── */
            int ch;
            int redraw = 0;
            while ((ch = uart_getc()) >= 0) {
                if (ch == '\n' || ch == '\r') {
                    if (rx_pos > 0) {
                        rx_buf[rx_pos] = '\0';
                        parse_line(rx_buf);
                        redraw = 1;
                    }
                    rx_pos = 0;
                } else if (rx_pos < RX_BUF_LEN - 1) {
                    rx_buf[rx_pos++] = (char)ch;
                }
            }
            if (redraw) {
                CruiseControl_Run();
                emit_output();
            }
        }

        for (volatile int i = 0; i < 20000; i++) {}
    }
    return 0;
}
