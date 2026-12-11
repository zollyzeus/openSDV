/*
 * qnx_gateway.c — CAN Gateway Domain for QNX Hypervisor SIL
 *
 * Models the CAN Gateway / Central Gateway safety partition:
 *   • Subscribes to ADAS SOME/IP on :30500 — speed, cruise-control state
 *   • Subscribes to BCM  SOME/IP on :30504 — door, turn, fuel flags
 *   • Subscribes to PT   SOME/IP on :30505 — BMS SoC, motor RPM
 *   • Translates to CAN-over-UDP frames → publishes on :30506
 *   • Receives CAN-over-UDP from HIL/host on :30507 → forwards upstream
 *   • SOME/IP-SD broadcasts OfferService every 3s (svc 0x0007)
 *
 * CAN-over-UDP frame (13 bytes):
 *   uint32_t can_id  (big-endian)
 *   uint8_t  dlc     (data length code, 0–8)
 *   uint8_t  data[8] (zero-padded)
 *
 * CAN IDs used (openSDV virtual bus):
 *   0x100  — VehicleSpeed  (data[0..1] = speed kph BE)
 *   0x101  — CruiseControl (data[0] = target_kph, data[1] = flags)
 *   0x200  — BCM_HMI_Status (data[0] = flags_lo, data[1] = flags_hi)
 *   0x201  — BCM_Safety     (data[0] = safety_pack)
 *   0x300  — PT_BMS         (data[0] = soc_pct, data[1..2] = cell_mv BE)
 *   0x301  — PT_Motor       (data[0..1] = rpm BE, data[2..3] = torque BE)
 *
 * Network: 192.168.15.2/30 (virtio-net to ECU hub at 192.168.15.1)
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
/* Ports and IDs                                                        */
/* ------------------------------------------------------------------ */
#define GW_CAN_PUB_PORT  30506
#define GW_CAN_SUB_PORT  30507
#define GW_SERVICE_ID    0x0007
#define SOMEIP_SD_PORT   30490
#define ECU_PORT         30500
#define BCM_PORT         30504
#define PT_PORT          30505

/* CAN IDs */
#define CAN_SPEED        0x100U
#define CAN_CC           0x101U
#define CAN_BCM_HMI      0x200U
#define CAN_BCM_SAFETY   0x201U
#define CAN_PT_BMS       0x300U
#define CAN_PT_MOTOR     0x301U

/* ------------------------------------------------------------------ */
/* CAN-over-UDP frame                                                   */
/* ------------------------------------------------------------------ */
typedef struct {
    uint32_t can_id;
    uint8_t  dlc;
    uint8_t  data[8];
} __attribute__((packed)) can_frame_t;  /* 13 bytes */

/* ------------------------------------------------------------------ */
/* Aggregated state from upstream ECUs                                  */
/* ------------------------------------------------------------------ */
typedef struct {
    uint16_t speed_kph;
    uint8_t  cc_target;
    uint8_t  cc_flags;
    uint8_t  bcm_flags_lo;
    uint8_t  bcm_flags_hi;
    uint8_t  bcm_safety;
    uint8_t  soc_pct;
    uint16_t cell_mv;
    uint16_t motor_rpm;
    int16_t  torque_nm;
} gw_state_t;

static gw_state_t  g_gw  = { .speed_kph=60, .soc_pct=80, .cell_mv=3900 };
static pthread_mutex_t g_mtx  = PTHREAD_MUTEX_INITIALIZER;
static slog2_buffer_t  g_slog = NULL;

static int g_pub_sock = -1;
static struct sockaddr_in g_pub_dst;

/* ------------------------------------------------------------------ */
/* CAN-over-UDP helpers                                                  */
/* ------------------------------------------------------------------ */
static void send_can(uint32_t id, const uint8_t *data, uint8_t dlc)
{
    can_frame_t f;
    f.can_id = htonl(id);
    f.dlc    = dlc;
    memset(f.data, 0, 8);
    if (dlc > 8) dlc = 8;
    memcpy(f.data, data, dlc);
    sendto(g_pub_sock, &f, sizeof(f), 0,
           (struct sockaddr*)&g_pub_dst, sizeof(g_pub_dst));
}

/* ------------------------------------------------------------------ */
/* SOME/IP listener — ADAS ECU (port 30500)                            */
/* ------------------------------------------------------------------ */
static void *adas_sub_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in sa = { .sin_family=AF_INET,
        .sin_port=htons(ECU_PORT), .sin_addr.s_addr=INADDR_ANY };
    bind(sock, (struct sockaddr*)&sa, sizeof(sa));
    uint8_t buf[64];
    while (1) {
        ssize_t n = recv(sock, buf, sizeof(buf), 0);
        if (n < 18) continue;
        uint16_t svc = (buf[0]<<8)|buf[1];
        uint16_t ev  = (buf[2]<<8)|buf[3];
        (void)ev;
        if (svc == 0x0001 || svc == 0x0CC0) {
            uint16_t spd = (buf[16]<<8)|buf[17];
            pthread_mutex_lock(&g_mtx);
            g_gw.speed_kph = spd;
            if (n >= 20) { g_gw.cc_flags = buf[18]; }
            if (n >= 22) { g_gw.cc_target = buf[19]; }
            pthread_mutex_unlock(&g_mtx);
            /* Translate → CAN */
            uint8_t d[2] = { spd>>8, spd&0xFF };
            send_can(CAN_SPEED, d, 2);
            uint8_t d2[2] = { g_gw.cc_target, g_gw.cc_flags };
            send_can(CAN_CC, d2, 2);
        }
    }
    close(sock); return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP listener — BCM (port 30504)                                 */
/* ------------------------------------------------------------------ */
static void *bcm_sub_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in sa = { .sin_family=AF_INET,
        .sin_port=htons(BCM_PORT), .sin_addr.s_addr=INADDR_ANY };
    bind(sock, (struct sockaddr*)&sa, sizeof(sa));
    uint8_t buf[64];
    while (1) {
        ssize_t n = recv(sock, buf, sizeof(buf), 0);
        if (n < 17) continue;
        uint16_t ev = (buf[2]<<8)|buf[3];
        pthread_mutex_lock(&g_mtx);
        if (ev == 0x8001 && n >= 18) {
            g_gw.bcm_flags_lo = buf[16];
            g_gw.bcm_flags_hi = buf[17];
            uint8_t d[2] = { g_gw.bcm_flags_lo, g_gw.bcm_flags_hi };
            pthread_mutex_unlock(&g_mtx);
            send_can(CAN_BCM_HMI, d, 2);
        } else if (ev == 0x8002 && n >= 17) {
            g_gw.bcm_safety = buf[16];
            uint8_t d[1] = { g_gw.bcm_safety };
            pthread_mutex_unlock(&g_mtx);
            send_can(CAN_BCM_SAFETY, d, 1);
        } else {
            pthread_mutex_unlock(&g_mtx);
        }
    }
    close(sock); return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP listener — Powertrain (port 30505)                          */
/* ------------------------------------------------------------------ */
static void *pt_sub_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in sa = { .sin_family=AF_INET,
        .sin_port=htons(PT_PORT), .sin_addr.s_addr=INADDR_ANY };
    bind(sock, (struct sockaddr*)&sa, sizeof(sa));
    uint8_t buf[64];
    while (1) {
        ssize_t n = recv(sock, buf, sizeof(buf), 0);
        if (n < 17) continue;
        uint16_t ev = (buf[2]<<8)|buf[3];
        if (ev == 0x8001 && n >= 20) {
            pthread_mutex_lock(&g_mtx);
            g_gw.soc_pct = buf[16];
            g_gw.cell_mv = (buf[17]<<8)|buf[18];
            pthread_mutex_unlock(&g_mtx);
            uint8_t d[3] = { buf[16], buf[17], buf[18] };
            send_can(CAN_PT_BMS, d, 3);
        } else if (ev == 0x8002 && n >= 21) {
            pthread_mutex_lock(&g_mtx);
            g_gw.motor_rpm = (buf[16]<<8)|buf[17];
            g_gw.torque_nm = (int16_t)((buf[18]<<8)|buf[19]);
            pthread_mutex_unlock(&g_mtx);
            uint8_t d[4] = { buf[16], buf[17], buf[18], buf[19] };
            send_can(CAN_PT_MOTOR, d, 4);
        }
    }
    close(sock); return NULL;
}

/* ------------------------------------------------------------------ */
/* CAN-from-host receiver (port 30507)                                  */
/* ------------------------------------------------------------------ */
static void *can_rx_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in sa = { .sin_family=AF_INET,
        .sin_port=htons(GW_CAN_SUB_PORT), .sin_addr.s_addr=INADDR_ANY };
    bind(sock, (struct sockaddr*)&sa, sizeof(sa));
    slog2f(g_slog, 0, SLOG2_INFO, "[GW] CAN-RX listening on :%d", GW_CAN_SUB_PORT);
    can_frame_t f;
    while (1) {
        ssize_t n = recv(sock, &f, sizeof(f), 0);
        if (n != sizeof(f)) continue;
        uint32_t id = ntohl(f.can_id);
        slog2f(g_slog, 0, SLOG2_DEBUG2,
               "[GW] CAN-RX id=0x%03x dlc=%u", id, f.dlc);
    }
    close(sock); return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP-SD OfferService                                             */
/* ------------------------------------------------------------------ */
static void *sd_thread_gw(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    struct sockaddr_in bcast = { .sin_family=AF_INET,
        .sin_port=htons(SOMEIP_SD_PORT), .sin_addr.s_addr=inet_addr("255.255.255.255") };
    uint32_t my_ip = 0;
    { int s2 = socket(AF_INET, SOCK_DGRAM, 0);
      struct sockaddr_in d = { .sin_family=AF_INET,
        .sin_addr.s_addr=inet_addr("255.255.255.255"), .sin_port=htons(SOMEIP_SD_PORT) };
      connect(s2,(struct sockaddr*)&d,sizeof(d));
      struct sockaddr_in src; socklen_t l=sizeof(src);
      getsockname(s2,(struct sockaddr*)&src,&l); close(s2);
      my_ip = src.sin_addr.s_addr; }
    uint16_t session = 0;
    uint8_t p[56];
    printf("[SD-GW] announcing svc=0x0007 (Gateway) port %d\n", GW_CAN_PUB_PORT);
    while (1) {
        memset(p,0,56);
        p[0]=0xFF;p[1]=0xFF;p[2]=0x81;p[3]=0x00;
        p[4]=0;p[5]=0;p[6]=0;p[7]=48;
        p[10]=(++session)>>8;p[11]=session&0xFF;
        p[12]=1;p[13]=1;p[14]=2;p[15]=0;
        p[23]=16; p[24]=1; p[27]=0x11;
        p[28]=GW_SERVICE_ID>>8;p[29]=GW_SERVICE_ID&0xFF;
        p[31]=1;p[32]=1;p[35]=5;p[39]=1;
        p[43]=12;p[45]=9;p[46]=4;
        memcpy(p+48,&my_ip,4);
        p[53]=0x11; /* UDP */
        p[54]=GW_CAN_PUB_PORT>>8;p[55]=GW_CAN_PUB_PORT&0xFF;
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
        .buffer_set_name = "opensdv_gw",
        .num_buffers = 1,
        .verbosity_level = SLOG2_INFO,
        .buffer_config[0] = { .buffer_name = "gw", .num_pages = 2 },
    };
    slog2_register(&cfg, &g_slog, 0);
    slog2f(g_slog, 0, SLOG2_INFO,
           "[GW] openSDV CAN Gateway starting (CAN-UDP pub=%d sub=%d)",
           GW_CAN_PUB_PORT, GW_CAN_SUB_PORT);

    /* Set up CAN publish socket */
    g_pub_sock = socket(AF_INET, SOCK_DGRAM, 0);
    int yes = 1; setsockopt(g_pub_sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    g_pub_dst.sin_family      = AF_INET;
    g_pub_dst.sin_port        = htons(GW_CAN_PUB_PORT);
    g_pub_dst.sin_addr.s_addr = INADDR_BROADCAST;

    pthread_t t_sd, t_adas, t_bcm, t_pt, t_canrx;
    pthread_create(&t_sd,    NULL, sd_thread_gw,   NULL);
    pthread_create(&t_adas,  NULL, adas_sub_thread, NULL);
    pthread_create(&t_bcm,   NULL, bcm_sub_thread,  NULL);
    pthread_create(&t_pt,    NULL, pt_sub_thread,   NULL);
    pthread_create(&t_canrx, NULL, can_rx_thread,   NULL);

    pthread_join(t_adas,  NULL);
    pthread_join(t_bcm,   NULL);
    pthread_join(t_pt,    NULL);
    pthread_join(t_canrx, NULL);
    pthread_join(t_sd,    NULL);
    return 0;
}
