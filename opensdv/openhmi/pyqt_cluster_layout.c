/* GENERATED from PyQtClusterDemo's workshop3_1.py (ZONE_COORDINATES, DECK_GRAPHICS decks 7-10,
 * TELL_TALES) — real coordinates, icons and chime assignments, reimplemented against this
 * project's deck/zone/telltale API instead of PyQt widgets. See pyqt_cluster_layout.h. */
#include "pyqt_cluster_layout.h"
#include "pyqt_cluster_icons.h"
#include "chimes_catalog.h"
#include <stddef.h>

/* The real reference design never has more than 7 tell-tale positions on
 * screen at once — several icons that can't realistically be active
 * together already share a single zone slot (see HMI_CLUSTER_TELLTALES'
 * zone_id comments below). The expanded tell-tale pack (VF-016/017/024/
 * 026/041/042) is slotted into these SAME 7 zones by category instead of
 * adding a second row — there is no zone 8-13 any more. */
const HmiZone HMI_CLUSTER_ZONES[7] = {
    { 1, 400, 40 }, { 2, 550, 40 }, { 3, 700, 40 }, { 4, 850, 40 },
    { 5, 1000, 40 }, { 6, 1150, 40 }, { 7, 1300, 40 },
};

static const HmiElement gear_p_elems[] = {
    { .type = HMI_ELEM_BITMAP, .x = 100, .y = 40, .bitmap = &gear_p1_bitmap },
};
static const HmiElement gear_d_elems[] = {
    { .type = HMI_ELEM_BITMAP, .x = 160, .y = 40, .bitmap = &gear_d1_bitmap },
};
static const HmiElement gear_n_elems[] = {
    { .type = HMI_ELEM_BITMAP, .x = 220, .y = 40, .bitmap = &gear_n1_bitmap },
};
static const HmiElement gear_r_elems[] = {
    { .type = HMI_ELEM_BITMAP, .x = 280, .y = 40, .bitmap = &gear_r1_bitmap },
};
const HmiCard HMI_CLUSTER_GEAR_CARDS[4] = {
    { gear_p_elems, 1 }, { gear_d_elems, 1 }, { gear_n_elems, 1 }, { gear_r_elems, 1 },
};

/* { bitmap, zone_id, blinking, duty_cycle, chime, chime_type, chime_duration_ms, chime_interval_ms } */
const HmiTellTaleSpec HMI_CLUSTER_TELLTALES[17] = {
    /* 51: TT001 Low Oil Level */
    { &tt_low_oil_level_bitmap, 2, 0, 0.5f, &HMI_CHIME_ENGINE_CHECK, HMI_CHIME_TWICE, 0, 300 },
    /* 52: TT003 Airbag Enabled (no chime) */
    { &tt_airbag_enabled_bitmap, 1, 0, 0.5f, NULL, HMI_CHIME_ONCE, 0, 0 },
    /* 53: TT005 Battery Level Low */
    { &tt_battery_low_1_bitmap, 2, 1, 0.6f, &HMI_CHIME_ENGINE_CHECK, HMI_CHIME_ONCE, 0, 0 },
    /* 54: TT007 Hazard — continuous blinker chime, indefinite (PyQtClusterDemo duration=-1) */
    { &tt_hazard_bitmap, 4, 0, 0.5f, &HMI_CHIME_BLINKER, HMI_CHIME_CONTINUOUS, 0, 500 },
    /* 55: TT008 Seatbelt — continuous, 90s auto-stop (PyQtClusterDemo duration=90) */
    { &tt_seatbelt_1_bitmap, 1, 0, 0.5f, &HMI_CHIME_JEEP_SEATBELT_ALERT, HMI_CHIME_CONTINUOUS,
      90000, 500 },
    /* 56: TT010 Low Fuel Warning */
    { &tt_low_fuel_warning_bitmap, 2, 0, 0.7f, &HMI_CHIME_LOW_FUEL, HMI_CHIME_ONCE, 0, 0 },
    /* 57: TT013 Low Beam (no chime) — zone 7, shared with Rear Fog below:
     * both are "rear-facing lighting state" icons, same category as the
     * existing High Beam/zone-6 + Front Fog pairing. */
    { &tt_low_beam_1_bitmap, 7, 0, 0.5f, NULL, HMI_CHIME_ONCE, 0, 0 },
    /* 58: TT014 High Beam (no chime) — zone 6, shared with Front Fog below */
    { &tt_high_beam_bitmap, 6, 0, 0.5f, NULL, HMI_CHIME_ONCE, 0, 0 },
    /* 59: TT016 Left Turn — continuous blinker chime, indefinite */
    { &tt_left_turn_bitmap, 3, 1, 0.5f, &HMI_CHIME_BLINKER, HMI_CHIME_CONTINUOUS, 0, 500 },
    /* 60: TT017 Right Turn — continuous blinker chime, indefinite */
    { &tt_right_turn_bitmap, 5, 1, 0.5f, &HMI_CHIME_BLINKER, HMI_CHIME_CONTINUOUS, 0, 500 },
    /* 61: TT018 Engine Temp Low (no chime) — zone 2, "vehicle system/fluid
     * warning" rotating slot, same category as Low Oil/Battery/Low Fuel
     * above and ABS/ESC/TPMS/HSA below. */
    { &tt_eng_temp_low_bitmap, 2, 1, 0.5f, NULL, HMI_CHIME_ONCE, 0, 0 },

    /* Expanded tell-tale pack (TelltaleMask2, CAN 0x232) — no dedicated
     * zones: every icon here shares an EXISTING zone with the original 11
     * icons it's most alike in category, exactly like the original 7-zone
     * design already shares zone 2 across 4 unrelated-but-never-
     * simultaneous warnings. This is a single row of 7 zones total, never
     * two. (A pre-existing, documented limitation of this zone system: two
     * telltales sharing a zone that both go active at once will overdraw
     * each other — true for the original 4-way zone-2 share too, not new
     * here.) */
    /* 62: VF-016 ABS Telltale — vehicle system fault, zone 2 */
    { &tt_abs_bitmap, 2, 0, 0.5f, &HMI_CHIME_ENGINE_CHECK, HMI_CHIME_ONCE, 0, 0 },
    /* 63: VF-017 ESC Telltale — vehicle system fault, zone 2 */
    { &tt_esc_bitmap, 2, 0, 0.5f, &HMI_CHIME_ENGINE_CHECK, HMI_CHIME_ONCE, 0, 0 },
    /* 64: VF-024 TPMS System Fault — vehicle system fault, zone 2 */
    { &tt_tpms_bitmap, 2, 1, 0.6f, &HMI_CHIME_ENGINE_CHECK, HMI_CHIME_ONCE, 0, 0 },
    /* 65: VF-026 Hill Start Assist (no chime, informational) — vehicle
     * system/informational, zone 2 */
    { &tt_hsa_bitmap, 2, 0, 0.5f, NULL, HMI_CHIME_ONCE, 0, 0 },
    /* 66: VF-041 Rear Fog Lamp (no chime) — rear-facing lighting, zone 7
     * (shared with Low Beam) */
    { &tt_rear_fog_bitmap, 7, 0, 0.5f, NULL, HMI_CHIME_ONCE, 0, 0 },
    /* 67: VF-042 Front Fog Lamp (no chime) — front-facing lighting, zone 6
     * (shared with High Beam) */
    { &tt_front_fog_bitmap, 6, 0, 0.5f, NULL, HMI_CHIME_ONCE, 0, 0 },
};
