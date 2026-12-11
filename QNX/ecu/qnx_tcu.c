/*
 * qnx_tcu.c — Telematics Control Unit for QNX Hypervisor SIL
 *
 * Demonstrates a QNX-native TCU domain running as a hypervisor guest:
 *   • SOME/IP subscriber on :30500 — receives vehicle data from ECU
 *   • SOME/IP subscriber on :30504 — receives body state from BCM
 *   • TCP JSON server on :9090 — serves current telemetry as one-line JSON
 *   • UDP telemetry publisher on :9092 — compact 1 Hz frames to openSDV host
 *   • DoIP proxy on :9091 — forwards UDS diagnostic requests to ECU :13400
 *
 * JSON endpoint (GET to :9090):
 *   {"speed":85,"rpm":2500,"gear":5,"cc":1,"door":0,"fuel":0,
 *    "tcu_uptime_s":123,"abs":0,"esc":0,"source":"BT","vol":40}
 *
 * Network: 192.168.13.2/30 (virtio-net to ECU hub at 192.168.13.1)
 * ECU SOME/IP arrives at 192.168.13.1 → subscribed on :30500 via SO_REUSEADDR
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
#include <fcntl.h>
#include <sys/select.h>

#include <sys/neutrino.h>
#include <sys/slog2.h>

/* ------------------------------------------------------------------ */
/* Ports                                                                */
/* ------------------------------------------------------------------ */
#define TCU_JSON_PORT   9090
#define TCU_PROXY_PORT  9091
#define TCU_TELEM_PORT  9092
#define ECU_SOMEIP_PORT 30500
#define BCM_SOMEIP_PORT 30504
#define ECU_DOIP_PORT   13400
#define SOMEIP_HDR_LEN  16

/* SOME/IP service IDs */
#define ECU_SVC_ID  0x0CC0
#define IVI_SVC_ID  0x0003
#define BCM_SVC_ID  0x0004

/* ------------------------------------------------------------------ */
/* Aggregated vehicle telemetry state                                   */
/* ------------------------------------------------------------------ */
typedef struct {
    uint16_t speed_kph;
    uint16_t rpm;
    int8_t   gear;
    uint8_t  cc_active;
    uint8_t  cc_target_kph;
    uint8_t  door_open;
    uint8_t  fuel_low;
    uint8_t  abs_active;
    uint8_t  esc_active;
    uint8_t  media_source;   /* 0=FM 1=BT 2=USB */
    uint8_t  media_volume;
    uint32_t uptime_s;
} tcu_state_t;

static tcu_state_t g_tcu = {
    .speed_kph    = 0,
    .rpm          = 0,
    .gear         = -1,
    .cc_active    = 0,
    .cc_target_kph= 0,
    .door_open    = 0,
    .fuel_low     = 0,
    .abs_active   = 0,
    .esc_active   = 0,
    .media_source = 0,
    .media_volume = 0,
    .uptime_s     = 0,
};
static pthread_mutex_t g_mtx  = PTHREAD_MUTEX_INITIALIZER;
static slog2_buffer_t  g_slog = NULL;

/* ------------------------------------------------------------------ */
/* SOME/IP helpers                                                      */
/* ------------------------------------------------------------------ */
static uint16_t read_u16_be(const uint8_t *p) {
    return ((uint16_t)p[0] << 8) | p[1];
}
static void write_u16_be(uint8_t *p, uint16_t v) { p[0] = v >> 8; p[1] = v; }
static void write_u32_be(uint8_t *p, uint32_t v) {
    p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v;
}

/* ------------------------------------------------------------------ */
/* SOME/IP listener — subscribes to ECU and BCM events                 */
/* ------------------------------------------------------------------ */
static void *someip_listener_thread(void *arg)
{
    (void)arg;

    /* Single UDP socket: bind :0 and select on two sockets for ECU and BCM ports */
    int sock_ecu = socket(AF_INET, SOCK_DGRAM, 0);
    int sock_bcm = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock_ecu < 0 || sock_bcm < 0) {
        perror("[TCU] SOME/IP socket"); return NULL;
    }

    int yes = 1;
    setsockopt(sock_ecu, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    setsockopt(sock_bcm, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    setsockopt(sock_ecu, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    setsockopt(sock_bcm, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));

    struct sockaddr_in sa_ecu = {
        .sin_family      = AF_INET,
        .sin_port        = htons(ECU_SOMEIP_PORT),
        .sin_addr.s_addr = INADDR_ANY,
    };
    struct sockaddr_in sa_bcm = {
        .sin_family      = AF_INET,
        .sin_port        = htons(BCM_SOMEIP_PORT),
        .sin_addr.s_addr = INADDR_ANY,
    };

    if (bind(sock_ecu, (struct sockaddr *)&sa_ecu, sizeof(sa_ecu)) < 0)
        perror("[TCU] bind ECU port");
    if (bind(sock_bcm, (struct sockaddr *)&sa_bcm, sizeof(sa_bcm)) < 0)
        perror("[TCU] bind BCM port");

    slog2f(g_slog, 0, SLOG2_INFO,
           "[TCU] SOME/IP listener: ECU :%d, BCM :%d",
           ECU_SOMEIP_PORT, BCM_SOMEIP_PORT);

    uint8_t buf[256];
    int maxfd = (sock_ecu > sock_bcm ? sock_ecu : sock_bcm) + 1;

    while (1) {
        fd_set fds;
        FD_ZERO(&fds);
        FD_SET(sock_ecu, &fds);
        FD_SET(sock_bcm, &fds);
        struct timeval tv = { .tv_sec = 1, .tv_usec = 0 };

        int r = select(maxfd, &fds, NULL, NULL, &tv);
        if (r <= 0) {
            /* 1s timeout — increment uptime */
            pthread_mutex_lock(&g_mtx);
            g_tcu.uptime_s++;
            pthread_mutex_unlock(&g_mtx);
            continue;
        }

        if (FD_ISSET(sock_ecu, &fds)) {
            int n = recv(sock_ecu, buf, sizeof(buf), 0);
            if (n >= SOMEIP_HDR_LEN) {
                uint16_t svc = read_u16_be(buf + 0);
                uint16_t ev  = read_u16_be(buf + 2);
                uint8_t *payload = buf + SOMEIP_HDR_LEN;
                int plen = n - SOMEIP_HDR_LEN;

                if (svc == ECU_SVC_ID && ev == 0x8001 && plen >= 6) {
                    /* CC ECU: speed(2) + cc_flags(1) + target(2) */
                    pthread_mutex_lock(&g_mtx);
                    g_tcu.speed_kph    = ((uint16_t)payload[0] << 8) | payload[1];
                    g_tcu.cc_active    = payload[2] & 0x01;
                    g_tcu.cc_target_kph= ((uint16_t)payload[3] << 8) | payload[4];
                    pthread_mutex_unlock(&g_mtx);
                }
            }
        }

        if (FD_ISSET(sock_bcm, &fds)) {
            int n = recv(sock_bcm, buf, sizeof(buf), 0);
            if (n >= SOMEIP_HDR_LEN) {
                uint16_t svc = read_u16_be(buf + 0);
                uint16_t ev  = read_u16_be(buf + 2);
                uint8_t *payload = buf + SOMEIP_HDR_LEN;
                int plen = n - SOMEIP_HDR_LEN;

                if (svc == BCM_SVC_ID && ev == 0x8001 && plen >= 1) {
                    /* BCM IC_HMI_Status: flags_lo */
                    pthread_mutex_lock(&g_mtx);
                    g_tcu.door_open = (payload[0] >> 0) & 1;
                    g_tcu.fuel_low  = (payload[0] >> 1) & 1;
                    pthread_mutex_unlock(&g_mtx);
                }
                if (svc == BCM_SVC_ID && ev == 0x8003 && plen >= 1) {
                    /* BCM TelltalesMask2: ABS/ESC bits */
                    pthread_mutex_lock(&g_mtx);
                    g_tcu.abs_active = (payload[0] >> 0) & 1;
                    g_tcu.esc_active = (payload[0] >> 1) & 1;
                    pthread_mutex_unlock(&g_mtx);
                }
            }
        }
    }
    close(sock_ecu);
    close(sock_bcm);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* JSON TCP server thread on :9090                                      */
/* ------------------------------------------------------------------ */
static void *json_server_thread(void *arg)
{
    (void)arg;
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) { perror("[TCU JSON] socket"); return NULL; }
    int yes = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    struct sockaddr_in sa = {
        .sin_family      = AF_INET,
        .sin_port        = htons(TCU_JSON_PORT),
        .sin_addr.s_addr = INADDR_ANY,
    };
    if (bind(srv, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
        perror("[TCU JSON] bind"); close(srv); return NULL;
    }
    listen(srv, 4);
    slog2f(g_slog, 0, SLOG2_INFO, "[TCU] JSON server on :%d", TCU_JSON_PORT);

    while (1) {
        struct sockaddr_in ca;
        socklen_t cal = sizeof(ca);
        int cli = accept(srv, (struct sockaddr *)&ca, &cal);
        if (cli < 0) continue;

        /* Read request (we respond to anything) */
        char req[256];
        recv(cli, req, sizeof(req) - 1, 0);

        pthread_mutex_lock(&g_mtx);
        tcu_state_t st = g_tcu;
        pthread_mutex_unlock(&g_mtx);

        static const char *src_names[] = {"FM", "BT", "USB"};
        char resp[512];
        int len = snprintf(resp, sizeof(resp),
            "HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n"
            "{\"speed\":%u,\"rpm\":%u,\"gear\":%d,\"cc\":%u,"
            "\"cc_target\":%u,\"door\":%u,\"fuel\":%u,"
            "\"abs\":%u,\"esc\":%u,"
            "\"media_source\":\"%s\",\"media_vol\":%u,"
            "\"tcu_uptime_s\":%u}\n",
            (unsigned)st.speed_kph,
            (unsigned)st.rpm,
            (int)st.gear,
            (unsigned)st.cc_active,
            (unsigned)st.cc_target_kph,
            (unsigned)st.door_open,
            (unsigned)st.fuel_low,
            (unsigned)st.abs_active,
            (unsigned)st.esc_active,
            src_names[st.media_source % 3],
            (unsigned)st.media_volume,
            (unsigned)st.uptime_s);
        send(cli, resp, len, 0);
        close(cli);
    }
    close(srv);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* UDP telemetry publisher — compact frame at 1 Hz to :9092            */
/* ------------------------------------------------------------------ */
static void *telem_pub_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("[TCU telem] socket"); return NULL; }

    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));

    /* Compact 10-byte telemetry frame:
     * speed(2) + rpm(2) + flags(1: cc|door|fuel|abs|esc) + cc_target(1) +
     * gear(1, signed) + media(1) + uptime(2) */
    struct sockaddr_in dst = {
        .sin_family = AF_INET,
        .sin_port   = htons(TCU_TELEM_PORT),
    };
    dst.sin_addr.s_addr = INADDR_BROADCAST;

    slog2f(g_slog, 0, SLOG2_INFO, "[TCU] UDP telemetry publisher on :%d (1 Hz)", TCU_TELEM_PORT);

    while (1) {
        sleep(1);

        pthread_mutex_lock(&g_mtx);
        tcu_state_t st = g_tcu;
        pthread_mutex_unlock(&g_mtx);

        uint8_t frame[10];
        write_u16_be(frame + 0, st.speed_kph);
        write_u16_be(frame + 2, st.rpm);
        frame[4] = (st.cc_active  << 0) |
                   (st.door_open  << 1) |
                   (st.fuel_low   << 2) |
                   (st.abs_active << 3) |
                   (st.esc_active << 4);
        frame[5] = st.cc_target_kph;
        frame[6] = (uint8_t)(int8_t)st.gear;
        frame[7] = (st.media_source & 0x03) | (st.media_volume << 2);
        write_u16_be(frame + 8, (uint16_t)(st.uptime_s & 0xFFFF));

        sendto(sock, frame, sizeof(frame), 0,
               (struct sockaddr *)&dst, sizeof(dst));
    }
    close(sock);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* DoIP proxy thread — :9091 → ECU :13400                              */
/* ------------------------------------------------------------------ */
static void *doip_proxy_thread(void *arg)
{
    (void)arg;
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) { perror("[TCU proxy] socket"); return NULL; }
    int yes = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    struct sockaddr_in sa = {
        .sin_family      = AF_INET,
        .sin_port        = htons(TCU_PROXY_PORT),
        .sin_addr.s_addr = INADDR_ANY,
    };
    if (bind(srv, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
        perror("[TCU proxy] bind"); close(srv); return NULL;
    }
    listen(srv, 2);
    slog2f(g_slog, 0, SLOG2_INFO,
           "[TCU] DoIP proxy on :%d → ECU 192.168.13.1:%d",
           TCU_PROXY_PORT, ECU_DOIP_PORT);

    while (1) {
        struct sockaddr_in ca;
        socklen_t cal = sizeof(ca);
        int cli = accept(srv, (struct sockaddr *)&ca, &cal);
        if (cli < 0) continue;

        /* Connect to ECU DoIP on the ECU-side link IP */
        int ecu = socket(AF_INET, SOCK_STREAM, 0);
        struct sockaddr_in ecu_addr = {
            .sin_family = AF_INET,
            .sin_port   = htons(ECU_DOIP_PORT),
        };
        ecu_addr.sin_addr.s_addr = inet_addr("192.168.13.1");

        if (connect(ecu, (struct sockaddr *)&ecu_addr, sizeof(ecu_addr)) < 0) {
            perror("[TCU proxy] connect to ECU");
            close(ecu);
            close(cli);
            continue;
        }

        /* Simple bidirectional proxy using select */
        uint8_t buf[1024];
        fd_set fds;
        int maxfd = (cli > ecu ? cli : ecu) + 1;

        int active = 1;
        while (active) {
            FD_ZERO(&fds);
            FD_SET(cli, &fds);
            FD_SET(ecu, &fds);
            struct timeval tv = { .tv_sec = 30, .tv_usec = 0 };
            if (select(maxfd, &fds, NULL, NULL, &tv) <= 0) break;

            if (FD_ISSET(cli, &fds)) {
                int n = recv(cli, buf, sizeof(buf), 0);
                if (n <= 0) { active = 0; break; }
                send(ecu, buf, n, 0);
            }
            if (FD_ISSET(ecu, &fds)) {
                int n = recv(ecu, buf, sizeof(buf), 0);
                if (n <= 0) { active = 0; break; }
                send(cli, buf, n, 0);
            }
        }
        close(ecu);
        close(cli);
    }
    close(srv);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP-SD OfferService                                             */
/* ------------------------------------------------------------------ */
#define TCU_SERVICE_ID  0x0005
#define TCU_SOMEIP_PORT 9090
#define SOMEIP_SD_PORT  30490

static void *sd_thread_tcu(void *arg)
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
    printf("[SD-TCU] announcing svc=0x0005 (Connectivity) port %d\n", TCU_JSON_PORT);
    while (1) {
        memset(p,0,56);
        p[0]=0xFF;p[1]=0xFF;p[2]=0x81;p[3]=0x00;
        p[4]=0;p[5]=0;p[6]=0;p[7]=48;
        p[10]=(++session)>>8;p[11]=session&0xFF;
        p[12]=1;p[13]=1;p[14]=2;p[15]=0;
        p[23]=16; p[24]=1; p[27]=0x11;
        p[28]=TCU_SERVICE_ID>>8;p[29]=TCU_SERVICE_ID&0xFF;
        p[31]=1;p[32]=1;p[35]=5;p[39]=1;
        p[43]=12;p[45]=9;p[46]=4;
        memcpy(p+48,&my_ip,4);
        p[53]=0x06; /* TCP */
        p[54]=TCU_JSON_PORT>>8;p[55]=TCU_JSON_PORT&0xFF;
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
        .buffer_set_name = "opensdv_tcu",
        .num_buffers = 1,
        .verbosity_level = SLOG2_INFO,
        .buffer_config[0] = { .buffer_name = "tcu", .num_pages = 2 },
    };
    slog2_register(&cfg, &g_slog, 0);
    slog2f(g_slog, 0, SLOG2_INFO,
           "[TCU] openSDV Telematics Unit starting — "
           "JSON :9090, proxy :9091, telem UDP :9092");

    pthread_t t_sub, t_json, t_telem, t_proxy, t_sd;
    pthread_create(&t_sd,    NULL, sd_thread_tcu,          NULL);
    pthread_create(&t_sub,   NULL, someip_listener_thread, NULL);
    pthread_create(&t_json,  NULL, json_server_thread,     NULL);
    pthread_create(&t_telem, NULL, telem_pub_thread,       NULL);
    pthread_create(&t_proxy, NULL, doip_proxy_thread,      NULL);

    pthread_join(t_sub,   NULL);
    pthread_join(t_json,  NULL);
    pthread_join(t_telem, NULL);
    pthread_join(t_proxy, NULL);
    pthread_join(t_sd,    NULL);
    return 0;
}
