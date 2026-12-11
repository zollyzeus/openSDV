/*
 * tasks.c — OSEK task bodies for the Instrument Cluster ECU.
 *
 * Tasks registered in main.c before StartOS():
 *
 *   Task_Can    (priority 4, alarm period 1):  drain SJA1000 RX FIFO, decode DBC frames
 *   Task_Uart   (priority 3, alarm period 1):  read & parse UART signals (fallback when no CAN)
 *   Task_Render (priority 2, alarm period 50): render HMI frame at ~20 Hz
 *   Task_House  (priority 1, alarm period 1000): housekeeping (watchdog, etc.)
 *
 * Signal source selection (set at startup by main.c):
 *   g_can_active = 1 → CAN path (vcan0 via kvaser_pci), Task_Uart is a no-op
 *   g_can_active = 0 → UART path (legacy bridge), Task_Can is registered but idle
 *
 * UART protocol fields (legacy / fallback):
 *   G:<0-3>  Gear, K:<hex>  Telltales, Z:<0-2>  Nav, M:<0-1>  Music, E:<0-1>  ECO
 */
#include "Os.h"
#include "signals.h"
#include "ic_layout.h"
#include "Uart_Mcal.h"
#include "Can_Mcal.h"
#include "Eth_Mcal.h"
#include "can_decode.h"
#include "someip_recv.h"
#include <stdlib.h>
#include <string.h>

/* Set to 1 by main.c when Can_Init() succeeds; 0 = UART fallback */
int g_can_active = 0;

/* Set to 1 by main.c when Eth_Init() succeeds */
int g_eth_active = 0;

/* Front framebuffer address — back buffer is g_canvas.pixels (set in main.c) */
#define FB_BASE 0x47100000UL
#define FB_SIZE ((size_t)(1920 * 720 * 4))

/* ---- UART line buffer (private to Task_Uart) ---- */
#define RX_BUF_LEN 256
static char rx_buf[RX_BUF_LEN];
static int  rx_pos = 0;

/* Monotonic ms counter — incremented by render period (50ms) each Task_Render call */
static uint32_t s_now_ms = 0;

static float field_float(const char *line, char key)
{
    char needle[3] = { key, ':', 0 };
    const char *p = strstr(line, needle);
    return p ? atof(p + 2) : 0.0f;
}

static int field_int(const char *line, char key)
{
    char needle[3] = { key, ':', 0 };
    const char *p = strstr(line, needle);
    return p ? atoi(p + 2) : 0;
}

static int has_field(const char *line, char key)
{
    char needle[3] = { key, ':', 0 };
    return strstr(line, needle) != NULL;
}

static void field_str(const char *line, char key, char *out, int out_len)
{
    char needle[3] = { key, ':', 0 };
    const char *p = strstr(line, needle);
    if (!p) return;
    p += 2;
    int i = 0;
    while (p[i] && p[i] != ' ' && i < out_len - 1) { out[i] = p[i]; i++; }
    out[i] = '\0';
}

/* Parse K:<hex> field (up to 32-bit hex telltale bitmask) */
static int field_hex(const char *line, char key)
{
    char needle[3] = { key, ':', 0 };
    const char *p = strstr(line, needle);
    if (!p) return 0;
    p += 2;
    int val = 0;
    while (*p) {
        char c = *p++;
        int d;
        if (c >= '0' && c <= '9')      d = c - '0';
        else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
        else break;
        val = val * 16 + d;
    }
    return val;
}

static void parse_line(const char *line)
{
    g_signals.v_speed    = field_float(line, 'V');
    g_signals.a_speed    = field_float(line, 'A');
    g_signals.cc_state   = field_int(line, 'S');
    g_signals.brake      = field_int(line, 'B');
    g_signals.pid_out    = field_float(line, 'P');
    g_signals.set_speed  = field_float(line, 'T');
    field_str(line, 'H', g_signals.hu_label, sizeof(g_signals.hu_label));
    g_signals.door_open  = field_int(line, 'D');
    g_signals.fuel_low   = field_int(line, 'F');
    g_signals.left_turn  = field_int(line, 'L');
    g_signals.right_turn = field_int(line, 'R');
    g_signals.high_beam  = field_int(line, 'X');
    g_signals.rpm        = field_float(line, 'N');
    /* Extended fields — only update when field is explicitly present */
    if (has_field(line, 'G')) g_signals.gear     = field_int(line, 'G');
    if (has_field(line, 'K')) g_signals.tt_mask  = field_hex(line, 'K');
    if (has_field(line, 'Z')) g_signals.nav_mode = field_int(line, 'Z');
    if (has_field(line, 'M')) g_signals.music_on  = field_int(line, 'M');
    if (has_field(line, 'E')) g_signals.eco_on    = field_int(line, 'E');
    if (has_field(line, 'Q')) g_signals.dtc_active = field_int(line, 'Q');
    /* DTC active forces telltale bit 11 (CHECK-ENGINE / MIL) on */
    if (g_signals.dtc_active)
        g_signals.tt_mask |= (1 << 11);
    else
        g_signals.tt_mask &= ~(1 << 11);
    /* Extended lowercase keys — VF-300+ features, present-only update */
    if (has_field(line, 'p')) g_signals.media_play     = field_int(line, 'p');
    if (has_field(line, 'v')) g_signals.media_volume   = field_int(line, 'v');
    if (has_field(line, 't')) g_signals.media_track_id = field_int(line, 't');
    if (has_field(line, 'w')) g_signals.warn_active    = field_int(line, 'w');
    if (has_field(line, 'c')) g_signals.warn_code      = field_int(line, 'c');
    if (has_field(line, 'q')) g_signals.warn_priority  = field_int(line, 'q');
    if (has_field(line, 'k')) g_signals.warn_category  = field_int(line, 'k');
    if (has_field(line, 'j')) g_signals.warn_count     = field_int(line, 'j');
    if (has_field(line, 'i')) g_signals.warn_index     = field_int(line, 'i');
    if (has_field(line, 'a')) g_signals.trip_dist_m    = field_int(line, 'a');
    if (has_field(line, 'b')) g_signals.trip_avg_kph   = field_int(line, 'b');
    if (has_field(line, 'f')) g_signals.trip_fuel_dL    = (int)(field_float(line, 'f') * 10 + 0.5f);
    if (has_field(line, 'g')) g_signals.trip_time_s    = field_int(line, 'g');
    if (has_field(line, 'e')) g_signals.ev_range_km     = field_int(line, 'e');
    if (has_field(line, 'r')) g_signals.ev_regen_kw    = field_int(line, 'r');
    if (has_field(line, 'y')) { int y = field_int(line, 'y');
                                g_signals.ev_ready   = y & 1;
                                g_signals.hvac_ac_on = (y >> 1) & 1; }
    if (has_field(line, 'x')) g_signals.hvac_setpoint_c = field_int(line, 'x');
    if (has_field(line, 'z')) g_signals.hvac_fan_speed  = field_int(line, 'z');
    if (has_field(line, 'o')) g_signals.lane_offset_cm  = field_int(line, 'o');
    if (has_field(line, 'l')) { int l = field_int(line, 'l');
                                g_signals.lka_active = l & 1;
                                g_signals.ldw_left   = (l >> 1) & 1;
                                g_signals.ldw_right  = (l >> 2) & 1; }
    if (has_field(line, 'n')) { int n = field_hex(line, 'n');
                                g_signals.sbelt_driver = n & 1;
                                g_signals.sbelt_pass   = (n >> 1) & 1;
                                g_signals.door_fl      = (n >> 2) & 1;
                                g_signals.door_fr      = (n >> 3) & 1;
                                g_signals.door_rl      = (n >> 4) & 1;
                                g_signals.door_rr      = (n >> 5) & 1;
                                g_signals.trunk_open   = (n >> 6) & 1;
                                g_signals.airbag_fault = (n >> 7) & 1; }
    if (has_field(line, 'd')) g_signals.nav_distance_m = field_int(line, 'd');
    if (has_field(line, 'h')) g_signals.heading_deg    = field_int(line, 'h');
    if (has_field(line, 'u')) g_signals.oil_life_pct   = field_int(line, 'u');
    if (has_field(line, 's')) g_signals.svc_due_km      = field_int(line, 's');
    if (has_field(line, 'm')) g_signals.tt_mask2       = field_int(line, 'm');
    if (has_field(line, 'C')) g_signals.nav_speed_limit= field_int(line, 'C');
    if (has_field(line, 'I')) g_signals.nav_eta_s      = field_int(line, 'I');
    if (has_field(line, 'J')) g_signals.ambient_temp_c = field_int(line, 'J');
    if (has_field(line, 'O')) g_signals.odometer_km    = field_int(line, 'O');
    g_signals.dirty = 1;
}

/* ---- Task bodies ---- */

/*
 * Task_Can — drain the SJA1000 RX FIFO and decode each frame.
 * Priority 4; registered only when g_can_active == 1.
 */
TASK(Task_Can)
{
    CanFrameType fr;
    while (Can_Receive(&fr) == CAN_E_OK)
        Can_DecodeFrame(&fr, &g_signals);
    TerminateTask();
}

/*
 * Task_Eth — drain the RTL8139 RX ring and decode SOME-IP notifications.
 * Priority 5 (highest); registered only when g_eth_active == 1.
 * Runs every 10 ms (less frequent than Task_Can — SOME-IP period is 200 ms).
 */
TASK(Task_Eth)
{
    static uint8_t eth_buf[ETH_MAX_FRAME];
    uint16_t eth_len;
    while (Eth_Receive(eth_buf, &eth_len, (uint16_t)ETH_MAX_FRAME) == ETH_E_OK)
        SomeIp_DecodeFrame(eth_buf, eth_len, &g_signals);
    TerminateTask();
}

TASK(Task_Uart)
{
    /* When CAN path is active, UART is not the signal source — drain but discard. */
    if (g_can_active) {
        TerminateTask();
        return;
    }
    sint16 ch;
    while ((ch = Uart_Read(UART_CHANNEL_0)) >= 0) {
        if (ch == '\n' || ch == '\r') {
            if (rx_pos > 0) {
                rx_buf[rx_pos] = '\0';
                parse_line(rx_buf);
            }
            rx_pos = 0;
        } else if (rx_pos < RX_BUF_LEN - 1) {
            rx_buf[rx_pos++] = (char)ch;
        }
    }
    TerminateTask();
}

TASK(Task_Render)
{
    s_now_ms += 50;  /* SW-IC-011: Task_Render alarm period = 50 ticks = 50 ms (20 Hz render loop) */
    ic_layout_service(s_now_ms);

    if (g_signals.dirty) {
        ic_layout_render(&g_canvas, &g_signals);
        /* Flip: blast completed back buffer to display front buffer atomically */
        memcpy((void *)FB_BASE, g_canvas.pixels, FB_SIZE);
        g_signals.dirty = 0;
    }
    TerminateTask();
}

TASK(Task_House)
{
    /* Housekeeping: future home for watchdog kick, DTC aging, NvM writes.
     * Currently a no-op — the OSEK structure is in place for when it matters. */
    TerminateTask();
}
