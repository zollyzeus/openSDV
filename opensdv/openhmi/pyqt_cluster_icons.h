#pragma once
#include "bitmap.h"

/*
 * Real icon assets imported from PyQtClusterDemo (workshop3_1.py's Images/ directory) via
 * tools/png_to_hmi_bitmap.py — pixel-for-pixel, not redrawn, so a layout authored against the
 * real DECK_GRAPHICS/TELL_TALES tables (see pyqt_cluster_layout.h) renders with the actual
 * reference art. See pyqt_cluster_icons.c for the generated pixel data.
 */

/* Gear indicator digits (DECK_GRAPHICS decks 7-10): "1" = normal, "2" = the demo's alternate
 * state for the same deck (PyQtClusterDemo authors two card variants per gear; only "1" is used
 * by pyqt_cluster_layout.h's gear deck, "2" is imported for completeness/future use). */
extern const HmiBitmap gear_p1_bitmap, gear_p2_bitmap;
extern const HmiBitmap gear_d1_bitmap, gear_d2_bitmap;
extern const HmiBitmap gear_n1_bitmap, gear_n2_bitmap;
extern const HmiBitmap gear_r1_bitmap, gear_r2_bitmap;

/* Tell-tale icons (TELL_TALES ids 51-61, first non-empty card variant of each). */
extern const HmiBitmap tt_low_oil_level_bitmap;      /* TT001 */
extern const HmiBitmap tt_min_oil_level_bitmap;      /* TT002 */
extern const HmiBitmap tt_airbag_enabled_bitmap;     /* TT003 */
extern const HmiBitmap tt_airbag_disabled_bitmap;    /* TT004 */
extern const HmiBitmap tt_battery_low_1_bitmap;      /* TT005 */
extern const HmiBitmap tt_battery_low_2_bitmap;      /* TT006 */
extern const HmiBitmap tt_hazard_bitmap;             /* TT007 */
extern const HmiBitmap tt_seatbelt_1_bitmap;         /* TT008 */
extern const HmiBitmap tt_seatbelt_2_bitmap;         /* TT009 */
extern const HmiBitmap tt_low_fuel_warning_bitmap;   /* TT010 */
extern const HmiBitmap tt_water_in_fuel_bitmap;      /* TT011 */
extern const HmiBitmap tt_loose_fuel_cap_bitmap;     /* TT012 */
extern const HmiBitmap tt_low_beam_1_bitmap;         /* TT013 */
extern const HmiBitmap tt_high_beam_bitmap;          /* TT014 */
extern const HmiBitmap tt_low_beam_2_bitmap;         /* TT015 */
extern const HmiBitmap tt_left_turn_bitmap;          /* TT016 */
extern const HmiBitmap tt_right_turn_bitmap;         /* TT017 */
extern const HmiBitmap tt_eng_temp_low_bitmap;       /* TT018 */
extern const HmiBitmap tt_eng_temp_high_1_bitmap;    /* TT019 */
extern const HmiBitmap tt_eng_temp_high_2_bitmap;    /* TT020 */

/* Additional icons imported for the upgraded IC layout (DECK_GRAPHICS equivalent items). */
extern const HmiBitmap eco_icon_bitmap;           /* DECK_GRAPHICS 5: ECO mode indicator     */
extern const HmiBitmap weather_icon_bitmap;       /* DECK_GRAPHICS 6: weather icon            */
extern const HmiBitmap nav_take_left_bitmap;      /* DECK_GRAPHICS 18 card 2: take left       */
extern const HmiBitmap nav_take_right_bitmap;     /* DECK_GRAPHICS 18 card 1: take right      */
extern const HmiBitmap nav_straight_bitmap;       /* DECK_GRAPHICS 18 card 3: continue fwd    */
extern const HmiBitmap mini_car_bitmap;           /* DECK_GRAPHICS 4: mini car (270x152) — small variant; see assets_large.h for full 540x304 */
extern const HmiBitmap music_cover_bitmap;        /* DECK_GRAPHICS 3: music cover (220x220) full size */
extern const HmiBitmap music_bgnd_bitmap;         /* DECK_GRAPHICS 2: music panel background (180x176) full size */

/* New telltale icons: VF-016 ABS, VF-017 ESC, VF-024 TPMS, VF-026 HSA, VF-041/042 fog */
extern const HmiBitmap tt_abs_bitmap;
extern const HmiBitmap tt_esc_bitmap;
extern const HmiBitmap tt_tpms_bitmap;
extern const HmiBitmap tt_hsa_bitmap;
extern const HmiBitmap tt_rear_fog_bitmap;
extern const HmiBitmap tt_front_fog_bitmap;

/* New nav maneuver icons (VF-064 upgrade) */
extern const HmiBitmap nav_roundabout_bitmap;
extern const HmiBitmap nav_uturn_bitmap;
extern const HmiBitmap nav_merge_bitmap;
