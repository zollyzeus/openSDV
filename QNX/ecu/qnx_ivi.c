/*
 * qnx_ivi.c — Infotainment/IVI domain controller for QNX Hypervisor SIL
 *
 * Demonstrates a QNX-native IVI domain running as a hypervisor guest:
 *   • SOME/IP publisher on :30503 — MediaStatus + HVACStatus events at 2 Hz
 *   • TCP command server on :30503 — play/pause/vol_up/vol_down/source/status
 *   • QNX RT timer (SIGEV_PULSE) for precise 500ms publish period
 *
 * SOME/IP service ID 0x0003 (IVI domain)
 *   event 0x8001: MediaStatus  — source(1) + play(1) + volume(1) + track(1) = 4 bytes
 *   event 0x8002: HVACStatus   — setpoint(1) + fan(1) + ac(1) + ambient(1) = 4 bytes
 *
 * MediaStatus demo cycle:
 *   Source rotates FM→BT→USB every 20s; volume steps 20→70 over 50 ticks;
 *   play = PLAYING(1) always; track increments every 30s.
 *
 * Network: 192.168.11.2/30 (virtio-net to ECU hub at 192.168.11.1)
 * Publishes SOME/IP to: 192.168.11.1:30503 (ECU) and 255.255.255.255:30503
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
/* SOME/IP constants (matches qnx_cruise_ecu.c layout exactly)        */
/* ------------------------------------------------------------------ */
#define SOMEIP_PORT     30503
#define IVI_SERVICE_ID  0x0003
#define EV_MEDIA        0x8001
#define EV_HVAC         0x8002
#define SOMEIP_HDR_LEN  16

/* ------------------------------------------------------------------ */
/* IVI state                                                           */
/* ------------------------------------------------------------------ */
typedef struct {
    uint8_t media_source;    /* 0=FM 1=BT 2=USB */
    uint8_t media_play;      /* 0=STOP 1=PLAY 2=PAUSE */
    uint8_t media_volume;    /* 0–100 */
    uint8_t media_track;     /* 0–255 */
    uint8_t hvac_setpoint_c; /* 16–30 */
    uint8_t hvac_fan_speed;  /* 0–7 */
    uint8_t hvac_ac_on;      /* 0/1 */
    uint8_t ambient_temp_c;  /* raw, displayed as (val - 40) °C */
    int     tcp_srv_fd;
} ivi_state_t;

static ivi_state_t g_ivi = {
    .media_source    = 0,   /* FM */
    .media_play      = 1,   /* PLAYING */
    .media_volume    = 40,
    .media_track     = 1,
    .hvac_setpoint_c = 20,
    .hvac_fan_speed  = 3,
    .hvac_ac_on      = 1,
    .ambient_temp_c  = 62,  /* 62 - 40 = 22 °C */
    .tcp_srv_fd      = -1,
};
static pthread_mutex_t g_mtx = PTHREAD_MUTEX_INITIALIZER;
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
    write_u16_be(pkt + 8, 0x0000);  /* client id */
    write_u16_be(pkt + 10, session);
    pkt[12] = 0x01;  /* protocol version */
    pkt[13] = 0x01;  /* interface version */
    pkt[14] = 0x02;  /* message type: notification */
    pkt[15] = 0x00;  /* return code: OK */
    memcpy(pkt + 16, payload, plen);
}

/* ------------------------------------------------------------------ */
/* SOME/IP publisher thread                                            */
/* ------------------------------------------------------------------ */
static void *someip_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("[IVI SOME/IP] socket"); return NULL; }

    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));

    /* Publish to ECU hub and broadcast */
    struct sockaddr_in dst_ecu = {
        .sin_family = AF_INET,
        .sin_port   = htons(SOMEIP_PORT),
    };
    dst_ecu.sin_addr.s_addr = inet_addr("192.168.11.1");  /* ECU hub */

    struct sockaddr_in dst_bc = {
        .sin_family = AF_INET,
        .sin_port   = htons(SOMEIP_PORT),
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

    uint8_t pkt[SOMEIP_HDR_LEN + 8];
    uint8_t payload[8];
    uint16_t session = 0;
    uint32_t tick = 0;
    struct _pulse pulse;

    slog2f(g_slog, 0, SLOG2_INFO,
           "[IVI] SOME/IP publisher started (svc=0x%04x, port=%d, 2 Hz)",
           IVI_SERVICE_ID, SOMEIP_PORT);

    while (1) {
        MsgReceivePulse(chid, &pulse, sizeof(pulse), NULL);
        session++;
        tick++;

        pthread_mutex_lock(&g_mtx);

        /* Advance demo state */
        if (tick % 40 == 0) {  /* every 20s: rotate source */
            g_ivi.media_source = (g_ivi.media_source + 1) % 3;
            static const char *src_names[] = {"FM", "BT", "USB"};
            slog2f(g_slog, 0, SLOG2_INFO,
                   "[IVI] Media source → %s", src_names[g_ivi.media_source]);
        }
        if (tick % 60 == 0) {  /* every 30s: next track */
            g_ivi.media_track++;
            slog2f(g_slog, 0, SLOG2_INFO,
                   "[IVI] Track → %u", g_ivi.media_track);
        }
        /* Volume ramp 20→70 over 50 ticks, then reset */
        if (tick % 100 < 50) {
            g_ivi.media_volume = 20 + (uint8_t)((tick % 100) * 1);
        } else {
            g_ivi.media_volume = 70;
        }

        /* Publish MediaStatus (event 0x8001) */
        payload[0] = g_ivi.media_source;
        payload[1] = g_ivi.media_play;
        payload[2] = g_ivi.media_volume;
        payload[3] = g_ivi.media_track;
        build_someip(pkt, IVI_SERVICE_ID, EV_MEDIA, payload, 4, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN + 4, 0,
               (struct sockaddr *)&dst_ecu, sizeof(dst_ecu));
        sendto(sock, pkt, SOMEIP_HDR_LEN + 4, 0,
               (struct sockaddr *)&dst_bc, sizeof(dst_bc));

        /* Publish HVACStatus (event 0x8002) */
        payload[0] = g_ivi.hvac_setpoint_c;
        payload[1] = g_ivi.hvac_fan_speed;
        payload[2] = g_ivi.hvac_ac_on;
        payload[3] = g_ivi.ambient_temp_c;
        build_someip(pkt, IVI_SERVICE_ID, EV_HVAC, payload, 4, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN + 4, 0,
               (struct sockaddr *)&dst_ecu, sizeof(dst_ecu));
        sendto(sock, pkt, SOMEIP_HDR_LEN + 4, 0,
               (struct sockaddr *)&dst_bc, sizeof(dst_bc));

        pthread_mutex_unlock(&g_mtx);
    }
    close(sock);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* TCP command server thread                                            */
/* ------------------------------------------------------------------ */
static void *tcp_thread(void *arg)
{
    (void)arg;
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) { perror("[IVI TCP] socket"); return NULL; }
    int yes = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    struct sockaddr_in sa = {
        .sin_family = AF_INET,
        .sin_port   = htons(SOMEIP_PORT),
        .sin_addr   = { .s_addr = INADDR_ANY },
    };
    if (bind(srv, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
        perror("[IVI TCP] bind"); close(srv); return NULL;
    }
    listen(srv, 4);
    slog2f(g_slog, 0, SLOG2_INFO, "[IVI] TCP command server on :%d", SOMEIP_PORT);

    while (1) {
        struct sockaddr_in ca;
        socklen_t cal = sizeof(ca);
        int cli = accept(srv, (struct sockaddr *)&ca, &cal);
        if (cli < 0) continue;

        char buf[256];
        int n = recv(cli, buf, sizeof(buf) - 1, 0);
        if (n > 0) {
            buf[n] = '\0';
            char resp[256];
            pthread_mutex_lock(&g_mtx);

            if      (strncmp(buf, "play",    4) == 0) { g_ivi.media_play = 1; snprintf(resp, sizeof(resp), "OK play\n"); }
            else if (strncmp(buf, "pause",   5) == 0) { g_ivi.media_play = 2; snprintf(resp, sizeof(resp), "OK pause\n"); }
            else if (strncmp(buf, "stop",    4) == 0) { g_ivi.media_play = 0; snprintf(resp, sizeof(resp), "OK stop\n"); }
            else if (strncmp(buf, "vol_up",  6) == 0) {
                if (g_ivi.media_volume < 100) g_ivi.media_volume++;
                snprintf(resp, sizeof(resp), "OK vol=%u\n", g_ivi.media_volume);
            }
            else if (strncmp(buf, "vol_down",8) == 0) {
                if (g_ivi.media_volume > 0)   g_ivi.media_volume--;
                snprintf(resp, sizeof(resp), "OK vol=%u\n", g_ivi.media_volume);
            }
            else if (strncmp(buf, "source",  6) == 0) {
                g_ivi.media_source = (g_ivi.media_source + 1) % 3;
                static const char *s[] = {"FM","BT","USB"};
                snprintf(resp, sizeof(resp), "OK source=%s\n", s[g_ivi.media_source]);
            }
            else {
                /* status query */
                static const char *src_n[] = {"FM","BT","USB"};
                static const char *play_n[] = {"STOP","PLAY","PAUSE"};
                snprintf(resp, sizeof(resp),
                    "{\"source\":\"%s\",\"play\":\"%s\",\"vol\":%u,\"track\":%u,"
                    "\"hvac_sp\":%u,\"fan\":%u,\"ac\":%u}\n",
                    src_n[g_ivi.media_source % 3],
                    play_n[g_ivi.media_play % 3],
                    g_ivi.media_volume, g_ivi.media_track,
                    g_ivi.hvac_setpoint_c, g_ivi.hvac_fan_speed, g_ivi.hvac_ac_on);
            }
            pthread_mutex_unlock(&g_mtx);
            send(cli, resp, strlen(resp), 0);
        }
        close(cli);
    }
    close(srv);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP-SD OfferService                                             */
/* ------------------------------------------------------------------ */
#define SOMEIP_SD_PORT 30490

static uint32_t sd_local_ip_ivi(void)
{
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    if (s < 0) return 0;
    struct sockaddr_in d = { .sin_family=AF_INET,
        .sin_addr.s_addr=inet_addr("255.255.255.255"), .sin_port=htons(SOMEIP_SD_PORT) };
    connect(s,(struct sockaddr*)&d,sizeof(d));
    struct sockaddr_in src; socklen_t l=sizeof(src);
    getsockname(s,(struct sockaddr*)&src,&l);
    close(s); return src.sin_addr.s_addr;
}

static void *sd_thread_ivi(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    struct sockaddr_in bcast = { .sin_family=AF_INET,
        .sin_port=htons(SOMEIP_SD_PORT), .sin_addr.s_addr=inet_addr("255.255.255.255") };
    uint32_t my_ip = sd_local_ip_ivi();
    uint16_t session = 0;
    uint8_t p[56];
    printf("[SD-IVI] announcing svc=0x0003 (IVI) port %d\n", SOMEIP_PORT);
    while (1) {
        memset(p,0,56);
        p[0]=0xFF;p[1]=0xFF;p[2]=0x81;p[3]=0x00;
        p[4]=0;p[5]=0;p[6]=0;p[7]=48;
        p[10]=(++session)>>8;p[11]=session&0xFF;
        p[12]=1;p[13]=1;p[14]=2;p[15]=0;
        p[23]=16; p[24]=1; p[27]=0x11;
        p[28]=IVI_SERVICE_ID>>8;p[29]=IVI_SERVICE_ID&0xFF;
        p[31]=1;p[32]=1;p[35]=5;p[39]=1;
        p[43]=12;p[45]=9;p[46]=4;
        memcpy(p+48,&my_ip,4);
        p[53]=0x11;p[54]=SOMEIP_PORT>>8;p[55]=SOMEIP_PORT&0xFF;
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
    /* slogger2 structured logging */
    slog2_buffer_set_config_t cfg = {
        .buffer_set_name = "opensdv_ivi",
        .num_buffers = 1,
        .verbosity_level = SLOG2_INFO,
        .buffer_config[0] = { .buffer_name = "ivi", .num_pages = 2 },
    };
    slog2_register(&cfg, &g_slog, 0);
    slog2f(g_slog, 0, SLOG2_INFO,
           "[IVI] openSDV IVI domain controller starting "
           "(SOME/IP svc=0x0003, port=%d, 2 Hz)", SOMEIP_PORT);

    pthread_t t_someip, t_tcp, t_sd;
    pthread_create(&t_someip, NULL, someip_thread,  NULL);
    pthread_create(&t_tcp,    NULL, tcp_thread,     NULL);
    pthread_create(&t_sd,     NULL, sd_thread_ivi,  NULL);

    pthread_join(t_someip, NULL);
    pthread_join(t_tcp,    NULL);
    pthread_join(t_sd,     NULL);
    return 0;
}
