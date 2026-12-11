#pragma once
#include <stdint.h>

#include "audio.h"
#include "bitmap.h"
#include "canvas.h"
#include "zone.h"

/*
 * Tell-tale warning lights: an icon placed in a named zone, with optional blinking and an
 * associated chime — the same four properties PyQtClusterDemo's TELL_TALES config gives each
 * warning icon (image, zone, blinking/duty_cycle, chime/chime_type/duration). One static
 * HmiTellTaleSpec per distinct warning (low fuel, airbag disabled, high beam, ...); one
 * HmiTellTale per on-screen slot that cycles through whichever spec is currently active there
 * (or none).
 */
typedef struct {
    const HmiBitmap *bitmap;
    int zone_id;
    int blinking;              /* 0/1 */
    float duty_cycle;          /* 0..1: fraction of each ~1s cycle the icon is visible while blinking */
    const HmiChime *chime;     /* NULL = silent */
    HmiChimeType chime_type;
    uint32_t chime_duration_ms;   /* HMI_CHIME_CONTINUOUS only; 0 = until deactivated */
    uint32_t chime_interval_ms;   /* gap between repeats for TWICE/CONTINUOUS */
} HmiTellTaleSpec;

typedef struct {
    const HmiTellTaleSpec *spec;  /* NULL = off */
    HmiChimePlayer chime_player;
    uint32_t activated_at_ms;
} HmiTellTale;

/* Activates `spec` on `tt`, triggering its chime (if any) immediately. */
void hmi_telltale_activate(HmiTellTale *tt, const HmiTellTaleSpec *spec, uint32_t now_ms,
                            int16_t chime_amplitude);
void hmi_telltale_deactivate(HmiTellTale *tt);

/* Call periodically (every main-loop tick is fine) to advance TWICE/CONTINUOUS chime repeats. */
void hmi_telltale_service(HmiTellTale *tt, uint32_t now_ms, int16_t chime_amplitude);

/* Draws the icon at its zone's position if active, applying the blink duty cycle. No-op if off
 * or (while blinking) currently in its "off" phase. */
void hmi_telltale_render(HmiCanvas *c, const HmiTellTale *tt, const HmiZone *zones, int zone_count,
                          uint32_t now_ms);

/* ── TT2 — 64-bit telltale mask word 2 (ADAS + extended lighting) ──────── */
/* Assigned in TelltalesSWC.c RE_Telltale2_20ms(); published via RTE port
 * PpTelltaleState_TelltaleBitmask2 and consumed by WarningManagerSWC. */
#define TT2_BIT_TIRE_RL       (1ULL <<  0)  /* VF-022 Tire Pressure RL */
#define TT2_BIT_STABILITY     (1ULL <<  1)  /* VF-025 Stability Control */
#define TT2_BIT_HILL_START    (1ULL <<  2)  /* VF-026 Hill Start Assist */
#define TT2_BIT_TRAILER_STAB  (1ULL <<  3)  /* VF-027 Trailer Stability */
#define TT2_BIT_LANE_KEEP     (1ULL <<  4)  /* VF-028 Lane Keep Aid */
#define TT2_BIT_DOOR_FL       (1ULL <<  5)  /* VF-029 Door Open FL */
#define TT2_BIT_TRUNK         (1ULL <<  6)  /* VF-034 Trunk Ajar */
#define TT2_BIT_TURN_R2       (1ULL <<  7)  /* VF-037 Turn Signal Right */
#define TT2_BIT_HIGHBEAM2     (1ULL <<  8)  /* VF-038 High Beam */
#define TT2_BIT_LOWBEAM2      (1ULL <<  9)  /* VF-039 Low Beam */
#define TT2_BIT_HAZARD2       (1ULL << 10)  /* VF-040 Hazard Lights */
#define TT2_BIT_REAR_FOG      (1ULL << 11)  /* VF-041 Rear Fog */
#define TT2_BIT_FRONT_FOG     (1ULL << 12)  /* VF-042 Front Fog */
#define TT2_BIT_AUTO_HEAD     (1ULL << 13)  /* VF-043 Auto Headlights */
#define TT2_BIT_CRUISE        (1ULL << 14)  /* VF-052 Cruise Control */
#define TT2_BIT_ACC_ACTIVE    (1ULL << 15)  /* VF-053 Adaptive CC */
#define TT2_BIT_LANE_DEPART   (1ULL << 16)  /* VF-054 Lane Departure Warn */
#define TT2_BIT_FCW           (1ULL << 17)  /* VF-055 Forward Collision Warn */
#define TT2_BIT_AEB           (1ULL << 18)  /* VF-056 AEB Active */
#define TT2_BIT_BSM_L         (1ULL << 19)  /* VF-057 Blind Spot Left */
#define TT2_BIT_BSM_R         (1ULL << 20)  /* VF-058 Blind Spot Right */
#define TT2_BIT_TSR           (1ULL << 21)  /* VF-059 Traffic Sign Recognition */
#define TT2_BIT_RCTA          (1ULL << 22)  /* VF-060 Rear Cross Traffic */
#define TT2_BIT_MIL2          (1ULL << 23)  /* VF-069 MIL (alias) */
#define TT2_BIT_SECOC_ALERT   (1ULL << 24)  /* VF-110 SecOC auth failure */
#define TT2_BIT_OTA_PENDING   (1ULL << 25)  /* VF-115 OTA update pending */
#define TT2_BIT_V2X_ACTIVE    (1ULL << 26)  /* VF-116–118 V2X advisory */
