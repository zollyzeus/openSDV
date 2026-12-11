#pragma once
/*
 * someip_udp_recv.h — UDP SOME/IP event receiver for the Sabre Lite HIL IC.
 *
 * Receives BCM svc 0x0004 events from UDOO Neo (linux_bcm_ecu) over Ethernet
 * multicast 239.0.0.1:30504 and writes decoded signal state to volatile globals.
 *
 * Threading model: someip_udp_recv_start() spawns a detached pthread that
 * writes only to the volatile globals below; the main render loop merges them
 * into g_signals before each frame via someip_udp_merge_signals().
 * 32-bit aligned volatile writes are atomic on ARM — no mutex needed here.
 *
 * Supported events (service 0x0004):
 *   0x8001  IC_HMI_Status  — door/fuel/turn/beam/music/eco/nav flags
 *   0x8002  TelltalesMask  — 11-bit tt_mask
 *   0x8003  SafetyPack     — seatbelt + door details
 */

#include <stdint.h>
#include "signals.h"

/* Signal state populated by the SOME/IP receiver thread. */
extern volatile uint32_t g_someip_hmi_flags;  /* IC_HMI_Status bit-field */
extern volatile uint32_t g_someip_tt_mask;    /* 11-bit telltale mask */
extern volatile uint32_t g_someip_safety;     /* SafetyPack byte0 */
extern volatile int      g_someip_active;     /* 1 once first packet received */
extern volatile int      g_someip_dirty;      /* set by recv thread, cleared by merge */
extern volatile int      g_someip_hvac_temp;  /* °C setpoint from HU (default 22) */
extern volatile int      g_someip_hvac_ac;    /* 0=off, 1=on */
extern volatile int      g_someip_hvac_fan;   /* fan speed 0-5 */
extern volatile int      g_someip_hvac_dirty; /* set by recv thread */

/* Head Unit climate service (svc 0x0007) event IDs */
#define SOMEIP_HU_SVC_ID     0x0007u
#define SOMEIP_HU_EV_TEMP    0x8010u
#define SOMEIP_HU_EV_AC      0x8011u
#define SOMEIP_HU_EV_FAN     0x8012u

/* IC_HMI_Status bit positions (match DBC ID 560 / linux_bcm_ecu encoding) */
#define SOMEIP_HMI_DOOR_OPEN  (1u << 0)
#define SOMEIP_HMI_FUEL_LOW   (1u << 1)
#define SOMEIP_HMI_LEFT_TURN  (1u << 2)
#define SOMEIP_HMI_RIGHT_TURN (1u << 3)
#define SOMEIP_HMI_HIGH_BEAM  (1u << 4)
#define SOMEIP_HMI_MUSIC_ON   (1u << 5)
#define SOMEIP_HMI_ECO_ON     (1u << 6)
#define SOMEIP_HMI_NAV_SHIFT  8u           /* bits [8:12] = nav_mode; 0xF = don't set */

/* Start the SOME/IP UDP receiver pthread (detached). Returns 0 on success. */
int someip_udp_recv_start(void);

/* Merge SOME/IP BCM signals into *sig. Call once per render frame.
 * No-ops if g_someip_dirty is 0 (no new packets since last merge). */
void someip_udp_merge_signals(IcSignals *sig);
