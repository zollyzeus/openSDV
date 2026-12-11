#pragma once
#include "deck.h"
#include "telltale.h"
#include "zone.h"

/*
 * Layout matched to PyQtClusterDemo (workshop3_1.py), so real assets, zone coordinates and
 * tell-tale behavior can be imported and reused for demo/testing instead of re-authored by hand.
 *
 * Resolution: PyQtClusterDemo's BG_RESOLUTION is 1920x720. Real PL110 hardware (and this
 * project's backend_pl110.c, verified against QEMU's own pl110.c model) can only address up to
 * 1024 columns — its LCDTiming0 width field is 6 bits of /4 units, (63+1)*4 = 1024 max — so a
 * genuine 1920-wide PL110 panel doesn't exist. 1920x720 is only reachable through
 * backend_ram.c's plain-RAM framebuffer (no CRTC, arbitrary size), which this project already
 * uses for Renode/host-verified targets. Use HMI_CLUSTER_WIDTH/HEIGHT with hmi_ram_init() for a
 * pixel-accurate match; PL110-backed hardware demos stay capped at 1024 wide (see
 * backend_pl110.h) and should rescale or crop instead of requesting this resolution directly.
 */
#define HMI_CLUSTER_WIDTH  1920
#define HMI_CLUSTER_HEIGHT 720

/* ZONE_COORDINATES: the original 7, single row at y=40, matching the
 * reference exactly. The expanded tell-tale pack re-uses these same 7
 * zones by category (see HMI_CLUSTER_TELLTALES) rather than adding a
 * second row. */
extern const HmiZone HMI_CLUSTER_ZONES[7];
#define HMI_CLUSTER_ZONE_COUNT 7

/* Gear indicator: DECK_GRAPHICS decks 7-10's "1" card variant, at their real x/y. */
extern const HmiCard HMI_CLUSTER_GEAR_CARDS[4];  /* index: 0=P, 1=D, 2=N, 3=R */

/* TELL_TALES ids 51-61, first non-empty card variant of each (11 entries), in table order, plus
 * 6 new entries (62-67) for the expanded tell-tale pack (VF-016/017/024/026/041/042) — these
 * share the SAME 7 zones as the original 11 by category (vehicle-system fault -> zone 2,
 * front/rear lighting -> zones 6/7), not new zones of their own. Zone ids, blinking/duty_cycle,
 * chime name and chime_type are copied from the real table; chime `duration`/`interval` of 0
 * there means "use this engine's default" (-1/continuous maps to duration_ms=0, i.e. indefinite
 * until hmi_telltale_deactivate()). */
extern const HmiTellTaleSpec HMI_CLUSTER_TELLTALES[17];
