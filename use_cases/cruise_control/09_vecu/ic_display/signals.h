#pragma once
/*
 * signals.h — shared signal state between OSEK tasks.
 *
 * Written by Task_Uart (parser), read by Task_Render.
 * No mutex needed: cooperative scheduler guarantees no concurrent access.
 */
#include "canvas.h"

typedef struct {
    float v_speed;
    float a_speed;
    float set_speed;
    float rpm;
    int   cc_state;
    int   brake;
    float pid_out;
    char  hu_label[16];
    int   door_open;
    int   fuel_low;
    int   left_turn;
    int   right_turn;
    int   high_beam;
    /* Extended signals — wired from new UART fields G:/K:/Z:/M:/E: */
    int   gear;       /* -1=auto(computed), 0=P, 1=D, 2=N, 3=R */
    int   tt_mask;    /* 11-bit bitmask: each bit forces one of HMI_CLUSTER_TELLTALES[0..10] on */
    int   nav_mode;   /* -1=auto(from L/R), 0=straight, 1=left, 2=right,
                          3=roundabout, 4=uturn, 5=merge (VF-064 upgrade) */
    int   music_on;   /* 1=show music player panel (default), 0=hide */
    int   eco_on;     /* 1=show ECO badge (default), 0=hide */
    int   dtc_active; /* 1=DTC present (Q: field); auto-or's into tt_mask bit 11 */

    /* Expanded tell-tale pack (TelltaleMask2, CAN 0x232) — bits map to
     * HMI_CLUSTER_TELLTALES[11..16]: 0=ABS 1=ESC 2=TPMS 3=HSA 4=RearFog 5=FrontFog */
    int   tt_mask2;

    /* VF-064/065/067: turn-by-turn nav upgrade (CAN 0x23A) */
    int   nav_speed_limit; /* km/h, 0=hide badge */
    int   nav_eta_s;       /* seconds, 0=hide ETA */

    /* VF-103/104/105: EV / battery status (CAN 0x244) */
    int   ev_range_km;
    int   ev_ready;
    int   ev_regen_kw;   /* signed, -50..+50 */

    /* VF-130/131/132: HVAC / climate (CAN 0x24E, 0x252) */
    int   hvac_setpoint_c;
    int   hvac_fan_speed;
    int   hvac_ac_on;
    int   ambient_temp_c;  /* ambient temperature °C, default 26; CAN 0x252 byte[0] - 40 */

    /* VF-064 nav distance (CAN 0x23A extended): metres to next manoeuvre */
    int   nav_distance_m;  /* 0 = use default "In 200 m" */

    /* VF-300..303: ADAS Lane Departure (CAN 0x2BC=700) */
    int   ldw_left;       /* 1 = left lane departure warning active */
    int   ldw_right;      /* 1 = right lane departure warning active */
    int   lka_active;     /* 1 = lane keep assist active */
    int   lane_offset_cm; /* signed offset -127..127 cm from lane centre */
    int   lane_conf_pct;  /* lane detection confidence 0..100 */

    /* VF-310..313: Media Player (CAN 0x2C6=710) */
    int   media_source;   /* 0=BT 1=USB 2=Radio 3=AUX 4=Stream */
    int   media_play;     /* 0=Stop 1=Play 2=Pause 3=FF */
    int   media_volume;   /* 0..63 */
    int   media_track_id; /* 0..8191 */

    /* VF-320..323: Warning Pack / round-robin (CAN 0x2D0=720) */
    int   warn_active;    /* 1 = at least one warning active */
    int   warn_priority;  /* 0=Info 1=Low 2=High 3=Critical */
    int   warn_code;      /* warning code 0..255 */
    int   warn_blink;     /* 1 = flash the banner */
    int   warn_category;  /* 0=ADAS..7=Diag */
    int   warn_count;     /* total warnings in queue */
    int   warn_index;     /* current display index */

    /* VF-330..333: Trip Data (CAN 0x2DA=730) */
    int   trip_dist_m;    /* 0..1048575 metres */
    int   trip_avg_kph;   /* 0..255 km/h */
    int   trip_fuel_dL;   /* 0..255 (x0.1 = L/100km) */
    int   trip_time_s;    /* 0..1048575 seconds */

    /* VF-340..342: Maintenance Status (CAN 0x2E4=740) */
    int   svc_due_km;     /* 0..65535 km until service */
    int   oil_life_pct;   /* 0..100 % oil life remaining */
    int   next_svc_type;  /* 0=OilFilter..7=Full */

    /* VF-350..353: Safety Pack (CAN 0x2EE=750) */
    int   sbelt_driver;   /* 0 = unbelted (warn) */
    int   sbelt_pass;     /* 0 = unbelted (warn) */
    int   door_fl;        /* 1 = open */
    int   door_fr;        /* 1 = open */
    int   door_rl;        /* 1 = open */
    int   door_rr;        /* 1 = open */
    int   trunk_open;     /* 1 = open */
    int   airbag_fault;   /* 1 = fault */

    /* VF-360..361: Vehicle Info (CAN 0x2F8=760) */
    int   odometer_km;    /* 0..8388607 km */
    int   heading_deg;    /* 0..359 degrees true north */

    int   dirty;      /* set by Task_Uart, cleared by Task_Render */
} IcSignals;

extern IcSignals  g_signals;
extern HmiCanvas  g_canvas;
