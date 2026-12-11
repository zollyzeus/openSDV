/*
 * someip_udp_recv.c — UDP SOME/IP event receiver for Sabre Lite HIL IC.
 *
 * Binds UDP :30504, joins multicast group 239.0.0.1, and processes
 * SOME/IP svc 0x0004 events from UDOO Neo (linux_bcm_ecu).
 * Runs as a detached pthread started by someip_udp_recv_start().
 */
#include "someip_udp_recv.h"

#include <arpa/inet.h>
#include <netinet/in.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

/* ── Exported volatile globals ──────────────────────────────────────────── */
volatile uint32_t g_someip_hmi_flags  = 0u;
volatile uint32_t g_someip_tt_mask    = 0u;
volatile uint32_t g_someip_safety     = 0u;
volatile int      g_someip_active     = 0;
volatile int      g_someip_dirty      = 0;
volatile int      g_someip_hvac_temp  = 22;  /* °C setpoint, default 22 */
volatile int      g_someip_hvac_ac    = 0;   /* 0=off, 1=on */
volatile int      g_someip_hvac_fan   = 0;   /* 0-5 */
volatile int      g_someip_hvac_dirty = 0;

/* ── SOME/IP constants ──────────────────────────────────────────────────── */
#define SOMEIP_BCM_SVC_ID    0x0004u
#define SOMEIP_BCM_EV_HMI    0x8001u
#define SOMEIP_BCM_EV_TT     0x8002u
#define SOMEIP_BCM_EV_SAFETY 0x8003u
#define SOMEIP_HU_SVC_ID     0x0007u   /* Android Head Unit climate service */
#define SOMEIP_HU_EV_TEMP    0x8010u   /* byte0 = setpoint °C (0=no change)  */
#define SOMEIP_HU_EV_AC      0x8011u   /* byte0 = ac_on (0/1)                */
#define SOMEIP_HU_EV_FAN     0x8012u   /* byte0 = fan_speed (0-5)            */
#define SOMEIP_EVENT_PORT    30504u
#define SOMEIP_EV_MCAST      "239.0.0.1"

static inline uint16_t get_be16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8u) | p[1]);
}

static void *recv_thread(void *arg)
{
    (void)arg;

    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("[someip] socket"); return NULL; }

    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    struct sockaddr_in sa = {0};
    sa.sin_family      = AF_INET;
    sa.sin_port        = htons(SOMEIP_EVENT_PORT);
    sa.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(sock, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
        perror("[someip] bind :30504"); close(sock); return NULL;
    }

    /* Join multicast group so we receive from UDOO Neo's multicast sends */
    struct ip_mreq mreq;
    inet_pton(AF_INET, SOMEIP_EV_MCAST, &mreq.imr_multiaddr);
    mreq.imr_interface.s_addr = htonl(INADDR_ANY);
    if (setsockopt(sock, IPPROTO_IP, IP_ADD_MEMBERSHIP, &mreq, sizeof(mreq)) < 0)
        perror("[someip] IP_ADD_MEMBERSHIP (unicast fallback still works)");

    printf("[someip] BCM receiver on %s:%u\n", SOMEIP_EV_MCAST, SOMEIP_EVENT_PORT);
    fflush(stdout);

    uint8_t buf[256];
    while (1) {
        ssize_t n = recv(sock, buf, sizeof(buf), 0);
        if (n < 16) continue;  /* must have full SOME/IP header */

        uint16_t svc   = get_be16(buf);
        uint16_t ev    = get_be16(buf + 2);
        uint8_t  mtype = buf[14];

        if (mtype != 0x02u)              continue;  /* NOTIFICATION only */
        if (svc != SOMEIP_BCM_SVC_ID && svc != SOMEIP_HU_SVC_ID) continue;

        const uint8_t *pl  = buf + 16;
        uint16_t       plen = (n > 16) ? (uint16_t)((size_t)n - 16u) : 0u;

        switch (ev) {
        /* ── Head Unit climate events (svc 0x0007) ── */
        case SOMEIP_HU_EV_TEMP:
            if (plen >= 1u && pl[0] != 0u) {
                g_someip_hvac_temp  = (int)pl[0];
                g_someip_hvac_dirty = 1;
                g_someip_active     = 1;
            }
            break;
        case SOMEIP_HU_EV_AC:
            if (plen >= 1u) {
                g_someip_hvac_ac    = (int)(pl[0] & 1u);
                g_someip_hvac_dirty = 1;
                g_someip_active     = 1;
            }
            break;
        case SOMEIP_HU_EV_FAN:
            if (plen >= 1u) {
                g_someip_hvac_fan   = (int)(pl[0] & 0x07u);
                g_someip_hvac_dirty = 1;
                g_someip_active     = 1;
            }
            break;

        /* ── BCM events (svc 0x0004) ── */
        case SOMEIP_BCM_EV_HMI:
            /* payload: byte0=flags, byte1 lower nibble=nav_mode */
            if (plen >= 2u) {
                uint32_t f = (uint32_t)pl[0] |
                             ((uint32_t)(pl[1] & 0x0Fu) << SOMEIP_HMI_NAV_SHIFT);
                g_someip_hmi_flags = f;
                g_someip_dirty  = 1;
                g_someip_active = 1;
            }
            break;

        case SOMEIP_BCM_EV_TT:
            /* payload: 2 bytes LE, 11-bit mask */
            if (plen >= 2u) {
                g_someip_tt_mask = (uint32_t)pl[0] |
                                   ((uint32_t)(pl[1] & 0x07u) << 8u);
                g_someip_dirty  = 1;
                g_someip_active = 1;
            }
            break;

        case SOMEIP_BCM_EV_SAFETY:
            /* payload: byte0 = seatbelt (bit0=driver, bit1=pass),
             *           byte1 = door_fl */
            if (plen >= 1u) {
                g_someip_safety = (uint32_t)pl[0] |
                                  ((plen >= 2u) ? ((uint32_t)pl[1] << 8u) : 0u);
                g_someip_dirty  = 1;
                g_someip_active = 1;
            }
            break;

        default:
            break;
        }
    }

    close(sock);
    return NULL;
}

int someip_udp_recv_start(void)
{
    pthread_t t;
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
    int r = pthread_create(&t, &attr, recv_thread, NULL);
    pthread_attr_destroy(&attr);
    return r;
}

/* Called by main render loop once per frame; merges BCM signals into *sig. */
void someip_udp_merge_signals(IcSignals *sig)
{
    if (!g_someip_dirty && !g_someip_hvac_dirty)
        return;

    if (g_someip_dirty) {
        uint32_t f = g_someip_hmi_flags;

        /* IC_HMI_Status bits → IcSignals fields */
        sig->door_open    = (int)((f >> 0u) & 1u);
        sig->fuel_low     = (int)((f >> 1u) & 1u);
        sig->left_turn    = (int)((f >> 2u) & 1u);
        sig->right_turn   = (int)((f >> 3u) & 1u);
        sig->high_beam    = (int)((f >> 4u) & 1u);
        sig->music_on     = (int)((f >> 5u) & 1u);
        sig->eco_on       = (int)((f >> 6u) & 1u);
        int nm = (int)((f >> SOMEIP_HMI_NAV_SHIFT) & 0xFu);
        if (nm != 0xF) sig->nav_mode = nm;

        /* TelltalesMask — from BCM, overrides CAN-sourced tt_mask */
        sig->tt_mask = (int)g_someip_tt_mask;

        /* SafetyPack */
        uint32_t sp = g_someip_safety;
        sig->sbelt_driver = (int)( sp       & 1u);
        sig->sbelt_pass   = (int)((sp >> 1u)& 1u);
        sig->door_fl      = (int)((sp >> 8u)& 1u);

        g_someip_dirty = 0;
    }

    if (g_someip_hvac_dirty) {
        sig->hvac_setpoint_c = g_someip_hvac_temp;
        sig->hvac_ac_on      = g_someip_hvac_ac;
        sig->hvac_fan_speed  = g_someip_hvac_fan;
        g_someip_hvac_dirty  = 0;
    }

    sig->dirty = 1;
}
