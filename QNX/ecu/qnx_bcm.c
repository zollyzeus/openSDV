/*
 * qnx_bcm.c — Body Controller Module for QNX Hypervisor SIL
 *
 * Demonstrates a QNX-native BCM domain running as a hypervisor guest:
 *   • SOME/IP publisher on :30504 — IC_HMI_Status + SafetyPack events at 2 Hz
 *   • QNX RT timer (SIGEV_PULSE) for precise 500ms publish period
 *   • Demo state machine: door/telltale/seatbelt event cycles
 *
 * SOME/IP service ID 0x0004 (BCM domain)
 *   event 0x8001: IC_HMI_Status — flags_lo(1) + flags_hi(1) = 2 bytes
 *                 flags_lo: bit0=door_open, bit1=fuel_low, bit2=left_turn,
 *                           bit3=right_turn, bit4=high_beam, bit5=music_on,
 *                           bit6=eco_on
 *                 flags_hi: NavMode[3:0] | TelltalesMask[7:4] (high nibble)
 *   event 0x8002: SafetyPack  — seatbelt_driver(1 bit) + seatbelt_pass +
 *                               door_FL/FR/RL/RR + trunk + airbag = 1 byte
 *   event 0x8003: TelltalesMask2 — 1 byte (ABS=bit0, ESC=bit1, TPMS=bit2, HSA=bit3)
 *
 * Demo pattern:
 *   t=0–14s:  nominal (doors closed, no telltales)
 *   t=15s:    door_open → t=20s: door closed
 *   t=10s:    left_turn → t=13s: off; t=23s: right_turn → t=26s: off (repeating)
 *   t=30s:    fuel_low pulse for 5s
 *   t=60s:    ABS/ESC momentary telltale (1s)
 *
 * Network: 192.168.12.2/30 (virtio-net to ECU hub at 192.168.12.1)
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>
#include <pthread.h>
#include <time.h>
#include <errno.h>

#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include <sys/neutrino.h>
#include <sys/slog2.h>

/* ------------------------------------------------------------------ */
/* SOME/IP constants                                                    */
/* ------------------------------------------------------------------ */
#define BCM_PORT        30504
#define BCM_SERVICE_ID  0x0004
#define EV_HMI_STATUS   0x8001
#define EV_SAFETY_PACK  0x8002
#define EV_TELLTALES2   0x8003
#define SOMEIP_HDR_LEN  16

/* IC_HMI_Status bit flags (byte 0) */
#define BCM_DOOR_OPEN   0x01
#define BCM_FUEL_LOW    0x02
#define BCM_LEFT_TURN   0x04
#define BCM_RIGHT_TURN  0x08
#define BCM_HIGH_BEAM   0x10
#define BCM_MUSIC_ON    0x20
#define BCM_ECO_ON      0x40

/* ------------------------------------------------------------------ */
/* BCM state                                                            */
/* ------------------------------------------------------------------ */
typedef struct {
    uint8_t flags_lo;      /* IC_HMI_Status byte 0 (door/turn/beam/etc.) */
    uint8_t flags_hi;      /* IC_HMI_Status byte 1 (nav mode low 4 bits) */
    uint8_t safety_pack;   /* seatbelt + door FL/FR/RL/RR + trunk + airbag */
    uint8_t telltales2;    /* ABS/ESC/TPMS/HSA bits */
} bcm_state_t;

static bcm_state_t g_bcm = {
    .flags_lo    = BCM_MUSIC_ON | BCM_ECO_ON,  /* music on, eco on */
    .flags_hi    = 0x0F,                         /* NavMode = 15 (none) */
    .safety_pack = 0x03,                         /* both seatbelts buckled */
    .telltales2  = 0x00,
};
static pthread_mutex_t g_mtx  = PTHREAD_MUTEX_INITIALIZER;
static slog2_buffer_t  g_slog = NULL;

/* ------------------------------------------------------------------ */
/* SOME/IP helpers                                                      */
/* ------------------------------------------------------------------ */
static void write_u16_be(uint8_t *p, uint16_t v) { p[0] = v >> 8; p[1] = v; }
static void write_u32_be(uint8_t *p, uint32_t v) {
    p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v;
}

static void build_someip(uint8_t *pkt, uint16_t svc, uint16_t ev,
                         const uint8_t *payload, int plen, uint16_t session)
{
    write_u16_be(pkt + 0, svc);
    write_u16_be(pkt + 2, ev);
    write_u32_be(pkt + 4, (uint32_t)(8 + plen));
    write_u16_be(pkt + 8,  0x0000);
    write_u16_be(pkt + 10, session);
    pkt[12] = 0x01;
    pkt[13] = 0x01;
    pkt[14] = 0x02;
    pkt[15] = 0x00;
    memcpy(pkt + 16, payload, plen);
}

/* ------------------------------------------------------------------ */
/* BCM demo state machine (500ms ticks)                                 */
/* ------------------------------------------------------------------ */
static void bcm_tick(uint32_t tick)
{
    uint32_t phase = tick % 120;  /* 60-second cycle */

    pthread_mutex_lock(&g_mtx);

    /* Turn signals: left 10–13s, right 23–26s (each cycle) */
    g_bcm.flags_lo &= ~(BCM_LEFT_TURN | BCM_RIGHT_TURN);
    if (phase >= 20 && phase < 26)
        g_bcm.flags_lo |= BCM_LEFT_TURN;
    if (phase >= 46 && phase < 52)
        g_bcm.flags_lo |= BCM_RIGHT_TURN;

    /* Door open 15–20s */
    if (phase == 30) {
        g_bcm.flags_lo |= BCM_DOOR_OPEN;
        g_bcm.safety_pack &= ~0x04;  /* FL door open */
        slog2f(g_slog, 0, SLOG2_INFO, "[BCM] Door FL opened");
    }
    if (phase == 40) {
        g_bcm.flags_lo &= ~BCM_DOOR_OPEN;
        g_bcm.safety_pack |=  0x04;  /* FL door closed */
        slog2f(g_slog, 0, SLOG2_INFO, "[BCM] Door FL closed");
    }

    /* Fuel low 30–35s */
    if (phase == 60) {
        g_bcm.flags_lo |= BCM_FUEL_LOW;
        slog2f(g_slog, 0, SLOG2_INFO, "[BCM] Fuel low warning");
    }
    if (phase == 70) {
        g_bcm.flags_lo &= ~BCM_FUEL_LOW;
    }

    /* ABS + ESC momentary at 60s */
    if (phase == 90) {
        g_bcm.telltales2 = 0x03;  /* ABS + ESC */
        slog2f(g_slog, 0, SLOG2_INFO, "[BCM] ABS/ESC active");
    }
    if (phase == 92) {
        g_bcm.telltales2 = 0x00;
    }

    pthread_mutex_unlock(&g_mtx);
}

/* ------------------------------------------------------------------ */
/* SOME/IP publisher thread                                             */
/* ------------------------------------------------------------------ */
static void *someip_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("[BCM SOME/IP] socket"); return NULL; }

    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));

    struct sockaddr_in dst_ecu = {
        .sin_family = AF_INET,
        .sin_port   = htons(BCM_PORT),
    };
    dst_ecu.sin_addr.s_addr = inet_addr("192.168.12.1");  /* ECU hub */

    struct sockaddr_in dst_bc = {
        .sin_family = AF_INET,
        .sin_port   = htons(BCM_PORT),
    };
    dst_bc.sin_addr.s_addr = INADDR_BROADCAST;

    /* QNX RT timer — 500 ms */
    int chid = ChannelCreate(0);
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    struct sigevent sev;
    memset(&sev, 0, sizeof(sev));
    sev.sigev_notify   = SIGEV_PULSE;
    sev.sigev_coid     = coid;
    sev.sigev_code     = _PULSE_CODE_MINAVAIL;
    sev.sigev_priority = SIGEV_PULSE_PRIO_INHERIT;
    timer_t tid;
    timer_create(CLOCK_MONOTONIC, &sev, &tid);
    struct itimerspec its = {
        .it_interval = { .tv_sec = 0, .tv_nsec = 500000000L },
        .it_value    = { .tv_sec = 0, .tv_nsec = 500000000L },
    };
    timer_settime(tid, 0, &its, NULL);

    uint8_t pkt[SOMEIP_HDR_LEN + 4];
    uint8_t payload[4];
    uint16_t session = 0;
    uint32_t tick = 0;
    struct _pulse pulse;

    slog2f(g_slog, 0, SLOG2_INFO,
           "[BCM] SOME/IP publisher started (svc=0x%04x, port=%d, 2 Hz)",
           BCM_SERVICE_ID, BCM_PORT);

    while (1) {
        MsgReceivePulse(chid, &pulse, sizeof(pulse), NULL);
        session++;
        tick++;

        bcm_tick(tick);

        pthread_mutex_lock(&g_mtx);

        /* IC_HMI_Status (event 0x8001) — 2 bytes */
        payload[0] = g_bcm.flags_lo;
        payload[1] = g_bcm.flags_hi;
        build_someip(pkt, BCM_SERVICE_ID, EV_HMI_STATUS, payload, 2, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN + 2, 0,
               (struct sockaddr *)&dst_ecu, sizeof(dst_ecu));
        sendto(sock, pkt, SOMEIP_HDR_LEN + 2, 0,
               (struct sockaddr *)&dst_bc, sizeof(dst_bc));

        /* SafetyPack (event 0x8002) — 1 byte */
        payload[0] = g_bcm.safety_pack;
        build_someip(pkt, BCM_SERVICE_ID, EV_SAFETY_PACK, payload, 1, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN + 1, 0,
               (struct sockaddr *)&dst_ecu, sizeof(dst_ecu));

        /* TelltalesMask2 (event 0x8003) — 1 byte */
        payload[0] = g_bcm.telltales2;
        build_someip(pkt, BCM_SERVICE_ID, EV_TELLTALES2, payload, 1, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN + 1, 0,
               (struct sockaddr *)&dst_ecu, sizeof(dst_ecu));
        sendto(sock, pkt, SOMEIP_HDR_LEN + 1, 0,
               (struct sockaddr *)&dst_bc, sizeof(dst_bc));

        pthread_mutex_unlock(&g_mtx);
    }
    close(sock);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP-SD OfferService                                             */
/* ------------------------------------------------------------------ */
#define SOMEIP_SD_PORT 30490

static void *sd_thread_bcm(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    struct sockaddr_in bcast = { .sin_family=AF_INET,
        .sin_port=htons(SOMEIP_SD_PORT), .sin_addr.s_addr=inet_addr("255.255.255.255") };
    /* Discover own IP via routing trick */
    uint32_t my_ip = 0;
    { int s2 = socket(AF_INET, SOCK_DGRAM, 0);
      struct sockaddr_in d = { .sin_family=AF_INET,
        .sin_addr.s_addr=inet_addr("255.255.255.255"), .sin_port=htons(30490) };
      connect(s2,(struct sockaddr*)&d,sizeof(d));
      struct sockaddr_in src; socklen_t l=sizeof(src);
      getsockname(s2,(struct sockaddr*)&src,&l); close(s2);
      my_ip = src.sin_addr.s_addr; }
    uint16_t session = 0;
    uint8_t p[56];
    printf("[SD-BCM] announcing svc=0x0004 (Body) port %d\n", BCM_PORT);
    while (1) {
        memset(p,0,56);
        p[0]=0xFF;p[1]=0xFF;p[2]=0x81;p[3]=0x00;
        p[4]=0;p[5]=0;p[6]=0;p[7]=48;
        p[10]=(++session)>>8;p[11]=session&0xFF;
        p[12]=1;p[13]=1;p[14]=2;p[15]=0;
        p[23]=16; p[24]=1; p[27]=0x11;
        p[28]=BCM_SERVICE_ID>>8;p[29]=BCM_SERVICE_ID&0xFF;
        p[31]=1;p[32]=1;p[35]=5;p[39]=1;
        p[43]=12;p[45]=9;p[46]=4;
        memcpy(p+48,&my_ip,4);
        p[53]=0x11;p[54]=BCM_PORT>>8;p[55]=BCM_PORT&0xFF;
        sendto(sock,p,56,0,(struct sockaddr*)&bcast,sizeof(bcast));
        sleep(3);
    }
    close(sock); return NULL;
}

/* ------------------------------------------------------------------ */
/* main                                                                 */
/* ------------------------------------------------------------------ */
int main(void)
{
    slog2_buffer_set_config_t cfg = {
        .buffer_set_name = "opensdv_bcm",
        .num_buffers = 1,
        .verbosity_level = SLOG2_INFO,
        .buffer_config[0] = { .buffer_name = "bcm", .num_pages = 2 },
    };
    slog2_register(&cfg, &g_slog, 0);
    slog2f(g_slog, 0, SLOG2_INFO,
           "[BCM] openSDV Body Controller starting "
           "(SOME/IP svc=0x0004, port=%d, 2 Hz)", BCM_PORT);

    pthread_t t_someip, t_sd;
    pthread_create(&t_sd, NULL, sd_thread_bcm, NULL);
    pthread_create(&t_someip, NULL, someip_thread, NULL);
    pthread_join(t_someip, NULL);
    pthread_join(t_sd, NULL);
    return 0;
}
