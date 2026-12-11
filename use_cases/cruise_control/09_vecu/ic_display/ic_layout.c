/*
 * ic_layout.c — Instrument Cluster HMI layout, PyQtClusterDemo exact match.
 *
 * Uses Noto Sans Bold digit sprites (same font HFBUBU falls back to on Ubuntu)
 * matching PyQtClusterDemo's workshop3_1.py coordinates and theme exactly.
 * All 11 TELL_TALES (ids 51-61) use the zone-based HmiTellTale system with
 * blinking, chimes (once/twice/continuous) and auto-stop, mirroring the
 * PyQtClusterDemo business logic.
 *
 * Background: RGB(225,225,225)  Text: #47473F  Accent: #76B047 green
 * Screen: 1920×720 ramfb.
 */

#include "canvas.h"
#include "text.h"
#include "widgets.h"
#include "bitmap.h"
#include "pyqt_cluster_layout.h"
#include "pyqt_cluster_icons.h"
#include "assets_large.h"
#include "font_sprites.h"
#include "telltale.h"
#include "signals.h"
#include "animation.h"
#include <string.h>
#include <stdio.h>
#include <stdint.h>

/* Frame counter (~20 Hz ticks, +50ms per render call) */
static uint32_t s_frame_ms = 0;

static HmiAnim      s_rpm_anim = { 0.0f, 0.0f, 0.15f };

/* Zone-based telltale state — one HmiTellTale per HMI_CLUSTER_TELLTALES entry
 * (11 original + 6 from the expanded tell-tale pack, VF-016/017/024/026/041/042) */
#define NUM_TELLTALES 17
static HmiTellTale s_tts[NUM_TELLTALES];
static int         s_tt_prev[NUM_TELLTALES];   /* previous 'want' state for rising/falling edge */

#define CHIME_AMP  8000   /* ~25% of INT16_MAX — audible but not harsh on QEMU/host */

/* ── Layout constants (match PyQtClusterDemo workshop3_1.py exactly) ──────── */

/* Navigation overlay (DECK 1) */
#define NAV_ROAD_X   430
#define NAV_ROAD_Y    45
#define NAV_VEC3_X   526
#define NAV_VEC3_Y    39
#define NAV_VEC2_X   956
#define NAV_VEC2_Y    39
#define NAV_VEC4_X   768  /* inner-left lane marking — matches DECK_GRAPHICS[1][1] */
#define NAV_VEC4_Y    45
#define NAV_VEC5_X   960  /* inner-right lane marking */
#define NAV_VEC5_Y    45
#define NAV_GUIDE_X  928
#define NAV_GUIDE_Y   31

/* Direction arrow + distance/street text (DECK 15, 18) */
#define NAV_ARROW_X  794
#define NAV_ARROW_Y  200
#define NAV_DIST_X   929
#define NAV_DIST_Y   200
#define NAV_STR_X    929
#define NAV_STR_Y    230

/* Mini car (DECK 4) */
#define CAR_X        690
#define CAR_Y        354

/* Top-right status bar — reference order: 08:30 | ☁ | 26°C | ECO (left→right)
 * Clock "08:30 AM" = 8 chars × 16px (8*scale) = 128px → ends at CLOCK_X+128.
 * WEATHER_X must clear that end; each subsequent item gaps ≥16px. */
#define CLOCK_X     1450
#define CLOCK_Y       60
#define WEATHER_X   1600
#define WEATHER_Y     44
#define TEMP_X      1664
#define TEMP_Y        60
#define ECO_X       1748
#define ECO_Y         56

/* Gear indicator (DECK 7-10) — top-left, aligned with the telltale row */
#define GEAR_X        95
#define GEAR_Y        50   /* 68 - 36/2, same row as telltales and status bar */

/* Speed (DECK 13): "85" at x=100, y=275, Noto Sans Bold 150pt (90×114 px/digit) */
#define SPD_NUM_X   100
#define SPD_NUM_Y   275
#define SPD_DIGITS    3
/* "km/h" unit label — rendered as real text (hmi_draw_string, not a
 * pre-rendered bitmap) so its baseline is computed the same way the "rpm"
 * label's is, instead of two different bitmap assets with their own
 * internal padding that don't actually line up. Bottom edge matches the
 * big digit's own bottom edge exactly (SPD_NUM_Y + SPD_DIGIT_H). */
#define UNIT_SCALE      3
#define UNIT_GLYPH_H    (8 * UNIT_SCALE)
#define SPD_UNIT_X    390
#define SPD_UNIT_Y    (SPD_NUM_Y + SPD_DIGIT_H - UNIT_GLYPH_H)

/* CC state text (below speed number) */
#define CC_X         90
#define CC_Y        420

/* Range bar — label sits INLINE to the right of the bar, matching the
 * reference PyQtClusterDemo design exactly (bar + "212km" on one line),
 * instead of a separate heading stacked above it (which both overlapped the
 * bar in the original bug report, and still read as a mismatched extra
 * heading once moved above). */
#define RANGE_BAR_X   90
#define RANGE_BAR_Y   575
#define RANGE_BAR_W   270
#define RANGE_BAR_H    14
#define RANGE_TEXT_X  (RANGE_BAR_X + RANGE_BAR_W + 16)
#define RANGE_TEXT_Y  (RANGE_BAR_Y - 4)

/* RPM — mirrors speed exactly: same digit sprite set/size (spd_digit_bitmap,
 * not the smaller rpm_digit_bitmap), same row (RPM_NUM_Y = SPD_NUM_Y), same
 * unit-label baseline offset from the number (RPM_UNIT_Y - RPM_NUM_Y ==
 * SPD_UNIT_Y - SPD_NUM_Y), placed where the media player used to be (now
 * removed) instead of stacked under speed. */
#define RPM_NUM_X   1430
#define RPM_NUM_Y   (SPD_NUM_Y)
#define RPM_DIGITS     4
#define RPM_UNIT_X  (RPM_NUM_X + RPM_DIGITS * SPD_DIGIT_W + 20)
#define RPM_UNIT_Y  (SPD_UNIT_Y)

/* VF-105 EV Ready telltale — small text badge, inline after the range label */
#define EV_READY_X   90
#define EV_READY_Y  601

/* VF-065 speed-limit badge — inside the nav card, anchored relative to the arrow */
#define SPEEDLIM_X   (NAV_ARROW_X - 70)
#define SPEEDLIM_Y   (NAV_ARROW_Y + 5)
#define SPEEDLIM_WH   50

/* VF-067 ETA text (third nav text line) */
#define NAV_ETA_X  (NAV_STR_X)
#define NAV_ETA_Y  (NAV_STR_Y + 28)

/* VF-130/131/132 HVAC widget — right pod, clear of RPM digits (ends ~y440) */
#define HVAC_X    1450
#define HVAC_Y     450

/* ── Init ─────────────────────────────────────────────────────────────────── */

void ic_layout_init(void)
{
    for (int i = 0; i < NUM_TELLTALES; i++) {
        HmiTellTale z = {0};
        s_tts[i]     = z;
        s_tt_prev[i] = 0;
    }
}

/* ── Telltale service (call every render tick) ───────────────────────────── */

void ic_layout_service(uint32_t now_ms)
{
    for (int i = 0; i < NUM_TELLTALES; i++)
        hmi_telltale_service(&s_tts[i], now_ms, CHIME_AMP);
}

/* ── Main render ─────────────────────────────────────────────────────────── */

void ic_layout_render(HmiCanvas *c, const IcSignals *s)
{
    s_frame_ms += 50;

    const float v_speed    = s->v_speed;
    const float rpm        = s->rpm;
    const int   cc_state   = s->cc_state;
    const float set_speed  = s->set_speed;
    const int   door_open  = s->door_open;
    const int   fuel_low   = s->fuel_low;
    const int   left_turn  = s->left_turn;
    const int   right_turn = s->right_turn;
    const int   high_beam  = s->high_beam;
    const int   tt_mask    = s->tt_mask;
    const int   tt_mask2   = s->tt_mask2;
    const int   eco_on     = s->eco_on;

    /* ── 0. Background ──────────────────────────────────────────────────── */
    hmi_fill(c, HMI_COL_PYQT_BG);

    /* ── 1. Navigation overlay (DECK 1) ──────────────────────────────────── */
    hmi_draw_bitmap_alpha(c, NAV_ROAD_X,  NAV_ROAD_Y,  &nav_road_surface_bitmap, 255);
    hmi_draw_bitmap_alpha(c, NAV_VEC3_X,  NAV_VEC3_Y,  &nav_vector3_bitmap,       255);
    hmi_draw_bitmap_alpha(c, NAV_VEC2_X,  NAV_VEC2_Y,  &nav_vector2_bitmap,       255);
    hmi_draw_bitmap_alpha(c, NAV_VEC4_X,  NAV_VEC4_Y,  &nav_vector4_bitmap,       255);
    hmi_draw_bitmap_alpha(c, NAV_VEC5_X,  NAV_VEC5_Y,  &nav_vector5_bitmap,       255);
    hmi_draw_bitmap_alpha(c, NAV_GUIDE_X, NAV_GUIDE_Y, &nav_guide_bitmap,         255);

    /* ── 2. Speed number — Noto Sans Bold sprite (matches PyQtClusterDemo) ─ */
    hmi_draw_int_sprites(c, SPD_NUM_X, SPD_NUM_Y,
                         (int)v_speed, SPD_DIGITS,
                         spd_digit_bitmap, SPD_DIGIT_W, 1);
    hmi_draw_string(c, SPD_UNIT_X, SPD_UNIT_Y, "km/h", HMI_COL_PYQT_TEXT, UNIT_SCALE);

    /* ── 3. Cruise-control state — only shown when engaged ─────────────── */
    if (cc_state > 0) {
        const char *state_str = (cc_state == 2) ? "CC  OVERRIDE" : "CC  ACTIVE";
        HmiPixel state_col    = (cc_state == 2) ? HMI_COL_OVERRIDE : HMI_COL_PYQT_GREEN;
        hmi_draw_string(c, CC_X, CC_Y, state_str, state_col, 2);
        char sbuf[20];
        snprintf(sbuf, sizeof(sbuf), "SET  %.0f km/h", set_speed);
        hmi_draw_string(c, CC_X, CC_Y + 24, sbuf, HMI_COL_PYQT_TEXT, 2);
    }

    /* ── 4. Range bar (DECK 14) — VF-103 Electric Range, real signal ──────── */
    {
        int range = s->ev_range_km;
        hmi_fill_rect(c, RANGE_BAR_X, RANGE_BAR_Y, RANGE_BAR_W, RANGE_BAR_H,
                      HMI_COL_PYQT_TRACK);
        int fw = (range * RANGE_BAR_W) / 400;
        if (fw > RANGE_BAR_W) fw = RANGE_BAR_W;
        if (fw > 0)
            hmi_fill_rect(c, RANGE_BAR_X, RANGE_BAR_Y, fw, RANGE_BAR_H,
                          HMI_COL_PYQT_GREEN);
        char rbuf[16];
        snprintf(rbuf, sizeof(rbuf), "%d km", range);
        hmi_draw_string(c, RANGE_TEXT_X, RANGE_TEXT_Y, rbuf, HMI_COL_PYQT_TEXT, 2);

        if (s->ev_ready)
            hmi_draw_string(c, EV_READY_X, EV_READY_Y, "EV READY", HMI_COL_PYQT_GREEN, 2);
    }

    /* ── 5. RPM digits — right pod ──────────────────────────────────────── */
    {
        s_rpm_anim.target = rpm;
        float rpm_disp = hmi_anim_step(&s_rpm_anim);
        hmi_draw_int_sprites(c, RPM_NUM_X, RPM_NUM_Y,
                             (int)rpm_disp, RPM_DIGITS,
                             spd_digit_bitmap, SPD_DIGIT_W, 1);
        hmi_draw_string(c, RPM_UNIT_X, RPM_UNIT_Y, "rpm", HMI_COL_PYQT_TEXT, UNIT_SCALE);
    }

    /* ── 6. Mini car (DECK 4) ─────────────────────────────────────────────── */
    hmi_draw_bitmap_alpha(c, CAR_X, CAR_Y, &mini_car_full_bitmap, 255);

    /* ── 7. Direction arrow + nav text (DECK 15, 18) ──────────────────────
     * VF-064 upgrade: nav_mode now also covers 3=roundabout, 4=uturn, 5=merge. */
    {
        const HmiBitmap *arrow;
        /* nav_mode: -1=auto from L/R signals, 0=straight, 1=left, 2=right,
           3=roundabout, 4=uturn, 5=merge */
        int nm = s->nav_mode;
        if (nm < 0) nm = left_turn ? 1 : (right_turn ? 2 : 0);
        switch (nm) {
            case 1:  arrow = &nav_take_left_bitmap;  break;
            case 2:  arrow = &nav_take_right_bitmap; break;
            case 3:  /* roundabout — asset pending */
            case 4:  /* uturn — asset pending */
            case 5:  /* merge — asset pending */
            default: arrow = &nav_straight_bitmap;   break;
        }
        hmi_draw_bitmap_alpha(c, NAV_ARROW_X, NAV_ARROW_Y, arrow, 255);
    }
    {
        char dbuf[24];
        int dm = s->nav_distance_m > 0 ? s->nav_distance_m : 200;
        if (dm >= 1000)
            snprintf(dbuf, sizeof(dbuf), "In %.1f km", dm / 1000.0f);
        else
            snprintf(dbuf, sizeof(dbuf), "In %d m", dm);
        hmi_draw_string(c, NAV_DIST_X, NAV_DIST_Y, dbuf,     HMI_COL_PYQT_TEXT,  2);
    }
    hmi_draw_string(c, NAV_STR_X,  NAV_STR_Y,  "MG Road",  HMI_COL_PYQT_MUTED, 2);

    /* VF-065 Speed-Limit Overlay — simple bordered badge above the arrow */
    if (s->nav_speed_limit > 0) {
        hmi_fill_rect(c, SPEEDLIM_X, SPEEDLIM_Y, SPEEDLIM_WH, SPEEDLIM_WH, HMI_COL_WHITE);
        hmi_fill_rect(c, SPEEDLIM_X + 4, SPEEDLIM_Y + 4, SPEEDLIM_WH - 8, SPEEDLIM_WH - 8,
                      HMI_COL_FAULT);
        hmi_fill_rect(c, SPEEDLIM_X + 8, SPEEDLIM_Y + 8, SPEEDLIM_WH - 16, SPEEDLIM_WH - 16,
                      HMI_COL_WHITE);
        char lbuf[8];
        snprintf(lbuf, sizeof(lbuf), "%d", s->nav_speed_limit);
        hmi_draw_string(c, SPEEDLIM_X + 10, SPEEDLIM_Y + 16, lbuf, HMI_COL_PYQT_TEXT, 2);
    }

    /* VF-067 ETA Display */
    if (s->nav_eta_s > 0) {
        char ebuf[24];
        snprintf(ebuf, sizeof(ebuf), "ETA %d min", (s->nav_eta_s + 30) / 60);
        hmi_draw_string(c, NAV_ETA_X, NAV_ETA_Y, ebuf, HMI_COL_PYQT_MUTED, 2);
    }

    /* ── 9. ECO, weather, temperature, clock (DECK 5, 6, 11, 12) ─────────── */
    if (eco_on)
        hmi_draw_bitmap_alpha(c, ECO_X, ECO_Y, &eco_icon_bitmap, 255);
    hmi_draw_bitmap_alpha(c, WEATHER_X, WEATHER_Y, &weather_icon_bitmap, 255);
    {
        char tbuf_temp[8];
        snprintf(tbuf_temp, sizeof(tbuf_temp), "%d\x01""C", s->ambient_temp_c);
        hmi_draw_string(c, TEMP_X, TEMP_Y, tbuf_temp, HMI_COL_PYQT_TEXT, 2);
    }
    {
        uint32_t total_s = s_frame_ms / 1000;
        int h  = (8  + (int)(total_s / 3600)) % 24;
        int m  = (30 + (int)((total_s % 3600) / 60)) % 60;
        int h12 = h % 12; if (!h12) h12 = 12;
        char tbuf[14];
        snprintf(tbuf, sizeof(tbuf), "%02d:%02d %s", h12, m, h < 12 ? "AM" : "PM");
        hmi_draw_string(c, CLOCK_X, CLOCK_Y, tbuf, HMI_COL_PYQT_TEXT, 2);
    }

    /* ── 9b. HVAC — one slim line, right pod bottom, only when fan running ─ */
    if (s->hvac_fan_speed > 0) {
        char hbuf[32];
        snprintf(hbuf, sizeof(hbuf), "%d\x01""C  FAN %d  %s",
                 s->hvac_setpoint_c, s->hvac_fan_speed,
                 s->hvac_ac_on ? "A/C ON" : "");
        hmi_draw_string(c, 1490, 580, hbuf, HMI_COL_PYQT_MUTED, 2);
    }

    /* ── 10. Zone-based telltale system (all 17 HMI_CLUSTER_TELLTALES) ─────
     *
     * Signal-to-TT mapping (matches PyQtClusterDemo TELL_TALES 51-61):
     *   bit 0  TT001 Low Oil Level      (zone 2) — test panel only
     *   bit 1  TT003 Airbag             (zone 1) — test panel only
     *   bit 2  TT005 Battery Low        (zone 2) — test panel only
     *   bit 3  TT007 Hazard             (zone 4) — L+R turn OR bit
     *   bit 4  TT008 Seatbelt           (zone 1) — door_open OR bit
     *   bit 5  TT010 Low Fuel           (zone 2) — fuel_low  OR bit
     *   bit 6  TT013 Low Beam           (zone 7) — test panel only
     *   bit 7  TT014 High Beam          (zone 6) — high_beam OR bit
     *   bit 8  TT016 Left Turn          (zone 3) — left_turn OR bit
     *   bit 9  TT017 Right Turn         (zone 5) — right_turn OR bit
     *   bit 10 TT018 Engine Temp Low    (zone 2) — test panel only
     */
    {
        int want[NUM_TELLTALES];
        want[0]  = (tt_mask >> 0)  & 1;
        want[1]  = (tt_mask >> 1)  & 1;
        want[2]  = (tt_mask >> 2)  & 1;
        want[3]  = ((tt_mask >> 3) & 1) | (left_turn & right_turn);
        want[4]  = ((tt_mask >> 4) & 1) | door_open;
        want[5]  = ((tt_mask >> 5) & 1) | fuel_low;
        want[6]  = (tt_mask >> 6)  & 1;
        want[7]  = ((tt_mask >> 7) & 1) | high_beam;
        want[8]  = ((tt_mask >> 8) & 1) | left_turn;
        want[9]  = ((tt_mask >> 9) & 1) | right_turn;
        want[10] = (tt_mask >> 10) & 1;
        /* Expanded tell-tale pack (TelltaleMask2): 11=ABS 12=ESC 13=TPMS
         * 14=HSA 15=RearFog 16=FrontFog */
        want[11] = (tt_mask2 >> 0) & 1;
        want[12] = (tt_mask2 >> 1) & 1;
        want[13] = (tt_mask2 >> 2) & 1;
        want[14] = (tt_mask2 >> 3) & 1;
        want[15] = (tt_mask2 >> 4) & 1;
        want[16] = (tt_mask2 >> 5) & 1;

        for (int i = 0; i < NUM_TELLTALES; i++) {
            if (want[i] && !s_tt_prev[i])
                hmi_telltale_activate(&s_tts[i], &HMI_CLUSTER_TELLTALES[i],
                                      s_frame_ms, CHIME_AMP);
            else if (!want[i] && s_tt_prev[i])
                hmi_telltale_deactivate(&s_tts[i]);
            s_tt_prev[i] = want[i];
        }

        /* Zone round-robin: when >1 TT shares a zone, only the slot at
         * (s_frame_ms/500 % count) renders per frame. Matches PyQtClusterDemo's
         * start_zone_round_robin() 500ms default interval and cycle_zone_telltales(). */
        {
            uint8_t zone_tt[7][NUM_TELLTALES];
            int     zone_len[7] = {0,0,0,0,0,0,0};

            for (int i = 0; i < NUM_TELLTALES; i++) {
                if (s_tts[i].spec == NULL) continue;
                int zi = s_tts[i].spec->zone_id - 1;
                if (zi >= 0 && zi < 7)
                    zone_tt[zi][zone_len[zi]++] = (uint8_t)i;
            }
            for (int i = 0; i < NUM_TELLTALES; i++) {
                if (s_tts[i].spec == NULL) continue;
                int zi = s_tts[i].spec->zone_id - 1;
                if (zi >= 0 && zi < 7 && zone_len[zi] > 1) {
                    uint32_t slot = (s_frame_ms / 500u) % (uint32_t)zone_len[zi];
                    if (zone_tt[zi][slot] != (uint8_t)i)
                        continue;
                }
                hmi_telltale_render(c, &s_tts[i],
                                    HMI_CLUSTER_ZONES, HMI_CLUSTER_ZONE_COUNT, s_frame_ms);
            }
        }
    }

    /* ── 11. Gear indicator (DECK 7-10) ──────────────────────────────────── */
    {
        /* P2/D2/N2/R2 PNGs are fully transparent placeholders in PyQtClusterDemo —
         * they carry no pixels and cannot be used as bitmaps. Use P1/D1/N1/R1 for
         * all positions: full alpha for the active gear, 70/255 (≈27%) for the rest.
         * Active gear is ALWAYS drawn (never disappears after power-up). */
        /* Standard PRND display order: P → R → N → D (left to right).
         * gval[i] = the gear value (signals.h: 0=P,1=D,2=N,3=R) that
         * each visual position represents, so the active highlight is
         * position-independent from the encoding. */
        const HmiBitmap *gmap[4]  = { &gear_p1_bitmap, &gear_r1_bitmap,
                                       &gear_n1_bitmap, &gear_d1_bitmap };
        static const int gval[4]  = { 0, 3, 2, 1 };
        int active_gear = s->gear;
        if (active_gear < 0 || active_gear > 3)
            active_gear = (v_speed < 0.5f && !cc_state) ? 0 : 1;

        int gx = GEAR_X;
        for (int i = 0; i < 4; i++) {
            hmi_draw_bitmap_alpha(c, gx, GEAR_Y, gmap[i],
                                  (gval[i] == active_gear) ? 255 : 70);
            gx += gmap[i]->width + 6;
        }
    }

    /* ── 12. ADAS Lane Departure (VF-300..303) ───────────────────────────── */
    {
        /* LKA active: green top band — 12px for clear visibility */
        if (s->lka_active && s->lane_conf_pct > 20)
            hmi_fill_rect(c, 0, 0, 1920, 12, HMI_COL_PYQT_GREEN);

        /* LDW alert: compact label below CC state (CC_Y+48 clears SET line at +24) */
        if (s->ldw_left || s->ldw_right) {
            const char *ldw_str = (s->ldw_left && s->ldw_right) ? "<< LDW >>" :
                                   s->ldw_left ? "<< LDW" : "LDW >>";
            hmi_draw_string(c, CC_X, CC_Y + 48, ldw_str, HMI_COL_OVERRIDE, 2);
        }
    }

    /* ── 13. Media player (VF-310..313) — right pod sub-menu, only when actively playing ─ */
    if (s->media_play > 0) {
        static const char *const PLAY_NAMES[] = {"STOP","PLAY","PAUS",">>>"};
        int play = (s->media_play >= 0 && s->media_play < 4) ? s->media_play : 0;
        hmi_draw_string(c, 1490, 190, "MUSIC",            HMI_COL_PYQT_GREEN, 3);
        char t1[24];
        snprintf(t1, sizeof(t1), "Track %d", s->media_track_id);
        hmi_draw_string(c, 1490, 230, t1,                 HMI_COL_PYQT_TEXT,  2);
        hmi_draw_string(c, 1490, 254, PLAY_NAMES[play],   HMI_COL_PYQT_MUTED, 2);
        /* Volume bar — thin progress only, no background patch */
        int vol_w = (s->media_volume * 240) / 63;
        if (vol_w > 0)
            hmi_fill_rect(c, 1490, 282, vol_w, 4, HMI_COL_PYQT_GREEN);
    }

    /* ── 14. Warning banner (VF-320..323) — ALERT ZONE: bottom of centre pod ──
     * Real clusters use a full-width centre strip for alerts so pods stay clean.
     * Alert zone: x=480..1430 (950 px), y=688..720.  Warning sits lower (y=688)
     * so safety pack (y=658) can stack above it when both are active. */
    if (s->warn_active) {
        static const char *const WARN_CAT[] = {"ADAS","SAFE","PWR","DOOR","SVC","NAV","DRV","DIAG"};
        static const HmiPixel WARN_COLS[] = {
            HMI_COL_PYQT_TEXT,
            HMI_COL_PYQT_MUTED,
            HMI_COL_OVERRIDE,
            HMI_COL_FAULT,
        };
        int pri = (s->warn_priority >= 0 && s->warn_priority < 4) ? s->warn_priority : 0;
        int cat = (s->warn_category >= 0 && s->warn_category < 8) ? s->warn_category : 0;
        int show = !s->warn_blink || ((s_frame_ms / 500u) & 1u);
        if (show) {
            char wbuf[48];
            if (s->warn_count > 1)
                snprintf(wbuf, sizeof(wbuf), "[%s] WARN %03d  (%d/%d)",
                         WARN_CAT[cat], s->warn_code, s->warn_index + 1, s->warn_count);
            else
                snprintf(wbuf, sizeof(wbuf), "[%s] WARN %03d",
                         WARN_CAT[cat], s->warn_code);
            hmi_draw_string(c, 490, 696, wbuf, WARN_COLS[pri], 2);
        }
    }

    /* ── 15. Trip computer (VF-330..333) — left pod, below CC state */
    if (s->trip_dist_m > 0) {
        char t1[32], t2[32];
        int dist_km = s->trip_dist_m / 1000;
        int th = s->trip_time_s / 3600;
        int tm = (s->trip_time_s % 3600) / 60;
        snprintf(t1, sizeof(t1), "%d km  %d km/h", dist_km, s->trip_avg_kph);
        snprintf(t2, sizeof(t2), "%02d:%02d  %.1f L/100", th, tm, s->trip_fuel_dL * 0.1f);
        hmi_draw_string(c, 90, 494, t1, HMI_COL_PYQT_TEXT,  2);
        hmi_draw_string(c, 90, 516, t2, HMI_COL_PYQT_MUTED, 2);
    }

    /* ── 16. Maintenance status (VF-340..342) — RIGHT POD, two clean lines ── */
    if (s->svc_due_km < 15000 || s->oil_life_pct < 100) {
        static const char *const SVC_TYPE[] = {"OIL","TYRE","BRK","AIR","INSP","DISC","COOL","FULL"};
        int svc = (s->next_svc_type >= 0 && s->next_svc_type < 8) ? s->next_svc_type : 0;
        HmiPixel svc_col = (s->svc_due_km < 1000 || s->oil_life_pct < 15) ?
                            HMI_COL_OVERRIDE : HMI_COL_PYQT_MUTED;
        char s1[24], s2[16];
        snprintf(s1, sizeof(s1), "%s  %d km", SVC_TYPE[svc], s->svc_due_km);
        snprintf(s2, sizeof(s2), "OIL  %d%%", s->oil_life_pct);
        hmi_draw_string(c, 1490, 476, s1, svc_col, 2);
        hmi_draw_string(c, 1490, 500, s2, svc_col, 2);
    }

    /* ── 17. Safety pack — seatbelt + door ajar (VF-350..353) ───────────── */
    /* ALERT ZONE upper row: x=480..1430, y=658..686. Same centre strip as warning
     * banner (§14) but stacked above it.  Airbag fault escalates to FAULT colour. */
    {
        int any_door  = s->door_fl | s->door_fr | s->door_rl | s->door_rr | s->trunk_open;
        int any_sbelt = !s->sbelt_driver | !s->sbelt_pass;
        if (any_door || any_sbelt || s->airbag_fault) {
            char safebuf[64];
            int pos = 0;
            if (!s->sbelt_driver) pos += snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "SB-DRV ");
            if (!s->sbelt_pass)   pos += snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "SB-PAS ");
            if (s->door_fl)       pos += snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "FL-DR ");
            if (s->door_fr)       pos += snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "FR-DR ");
            if (s->door_rl)       pos += snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "RL-DR ");
            if (s->door_rr)       pos += snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "RR-DR ");
            if (s->trunk_open)    pos += snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "TRUNK ");
            if (s->airbag_fault)  { (void)pos; snprintf(safebuf+pos, (int)sizeof(safebuf)-pos, "AIRBAG FAULT"); }
            hmi_draw_string(c, 490, 658, safebuf,
                            s->airbag_fault ? HMI_COL_FAULT : HMI_COL_OVERRIDE, 2);
        }
    }

    /* ── 18. Vehicle info — odometer + compass (VF-360..361) ─────────────── */
    /* Bottom-centre at y=695. Suppressed whenever alert zone is occupied. */
    {
        int any_door  = s->door_fl | s->door_fr | s->door_rl | s->door_rr | s->trunk_open;
        int any_sbelt = !s->sbelt_driver | !s->sbelt_pass;
        int alert_active = s->warn_active || any_door || any_sbelt || s->airbag_fault;
        if (!alert_active) {
            static const char *const COMPASS[] = {"N","NE","E","SE","S","SW","W","NW"};
            int pt = (int)((s->heading_deg + 22) / 45) % 8;
            char obuf[32];
            snprintf(obuf, sizeof(obuf), "%d km  %s", s->odometer_km, COMPASS[pt]);
            hmi_draw_string(c, 820, 695, obuf, HMI_COL_PYQT_MUTED, 2);
        }
    }
}
