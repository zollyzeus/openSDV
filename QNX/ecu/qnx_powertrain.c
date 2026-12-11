/*
 * qnx_powertrain.c — Powertrain Domain Controller for QNX Hypervisor SIL
 *
 * Models the Powertrain safety partition (ASIL C/D):
 *   • SOME/IP publisher on :30505 — BMS (battery) + motor controller at 2 Hz
 *   • Subscribes to ADAS speed from ECU :30500 to derive motor RPM
 *   • SOME/IP-SD broadcasts OfferService every 3s (svc 0x0006)
 *   • TCP JSON server on :30508 — instant state snapshot
 *
 * SOME/IP service ID 0x0006 (Powertrain domain)
 *   event 0x8001: BMS state — soc_pct(1) + cell_mv_hi(2) + temp_c(1) = 4 bytes
 *   event 0x8002: Motor state — rpm(2) + torque_nm(2) + regen_pct(1) = 5 bytes
 *   event 0x8003: Drivetrain — gear_pos(1) + ready_flags(1) = 2 bytes
 *
 * BMS demo cycle (120s):
 *   SoC drains 100 → 20% over cycle; charging pulse simulated at 60s
 *   Cell voltage 3900 mV nominal; temp 25°C nominal, +5°C under load
 *
 * Network: 192.168.14.2/30 (virtio-net to ECU hub at 192.168.14.1)
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>
#include <pthread.h>
#include <time.h>
#include <errno.h>
#include <math.h>

#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include <sys/neutrino.h>
#include <sys/slog2.h>

/* ------------------------------------------------------------------ */
/* Constants                                                            */
/* ------------------------------------------------------------------ */
#define PT_PORT          30505
#define PT_JSON_PORT     30508
#define PT_SERVICE_ID    0x0006
#define EV_BMS           0x8001
#define EV_MOTOR         0x8002
#define EV_DRIVETRAIN    0x8003
#define SOMEIP_HDR_LEN   16
#define ECU_SOMEIP_PORT  30500
#define SOMEIP_SD_PORT   30490

/* ------------------------------------------------------------------ */
/* Powertrain state                                                      */
/* ------------------------------------------------------------------ */
typedef struct {
    uint8_t  soc_pct;       /* 0–100 % */
    uint16_t cell_mv;       /* millivolts (3400–4200) */
    int8_t   temp_c;        /* battery temperature °C */
    uint16_t motor_rpm;     /* 0–8000 */
    int16_t  torque_nm;     /* -200…+400 Nm (regen negative) */
    uint8_t  regen_pct;     /* regenerative braking 0–100% */
    uint8_t  gear_pos;      /* 0=Park,1=Rev,2=Neutral,3=Drive */
    uint8_t  ready_flags;   /* bit0=HV_Ready, bit1=Inv_Ready, bit2=Coolant_OK */
} pt_state_t;

static pt_state_t  g_pt = {
    .soc_pct    = 80,
    .cell_mv    = 3900,
    .temp_c     = 25,
    .motor_rpm  = 0,
    .torque_nm  = 0,
    .regen_pct  = 0,
    .gear_pos   = 3,  /* Drive */
    .ready_flags = 0x07,
};
static pthread_mutex_t g_mtx  = PTHREAD_MUTEX_INITIALIZER;
static slog2_buffer_t  g_slog = NULL;

/* Speed received from ADAS ECU (kph) */
static volatile uint16_t g_speed_kph = 60;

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
    pkt[12] = 0x01; pkt[13] = 0x01; pkt[14] = 0x02; pkt[15] = 0x00;
    memcpy(pkt + 16, payload, plen);
}

/* ------------------------------------------------------------------ */
/* ADAS speed subscriber                                               */
/* ------------------------------------------------------------------ */
static void *speed_sub_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in sa = { .sin_family=AF_INET,
        .sin_port=htons(ECU_SOMEIP_PORT), .sin_addr.s_addr=INADDR_ANY };
    bind(sock, (struct sockaddr*)&sa, sizeof(sa));
    uint8_t buf[64];
    while (1) {
        ssize_t n = recv(sock, buf, sizeof(buf), 0);
        if (n >= 18) {
            uint16_t svc = (buf[0]<<8)|buf[1];
            if (svc == 0x0001 || svc == 0x0CC0) {
                uint16_t spd = (buf[16]<<8)|buf[17];
                g_speed_kph = spd;
            }
        }
    }
    close(sock); return NULL;
}

/* ------------------------------------------------------------------ */
/* Powertrain tick — derive motor state from speed                     */
/* ------------------------------------------------------------------ */
static void pt_tick(uint32_t tick)
{
    uint32_t phase = tick % 240;  /* 120-second cycle at 2 Hz */
    uint16_t spd   = g_speed_kph;

    pthread_mutex_lock(&g_mtx);

    /* Motor RPM: roughly 80 RPM/kph for a typical EV final drive */
    g_pt.motor_rpm = (uint16_t)(spd * 80);
    if (g_pt.motor_rpm > 8000) g_pt.motor_rpm = 8000;

    /* Torque — positive under acceleration, 0 at cruise, negative regen */
    if (spd > 100) {
        g_pt.torque_nm  = -80;
        g_pt.regen_pct  = 30;
    } else if (spd > 50) {
        g_pt.torque_nm  = 120;
        g_pt.regen_pct  = 0;
    } else if (spd > 0) {
        g_pt.torque_nm  = 200;
        g_pt.regen_pct  = 0;
    } else {
        g_pt.torque_nm  = 0;
        g_pt.regen_pct  = 0;
    }

    /* BMS: drain 0.1% per 500ms tick, charge pulse at phase=120 */
    if (phase == 120) {
        g_pt.soc_pct = 95;
        g_pt.cell_mv = 4100;
        slog2f(g_slog, 0, SLOG2_INFO, "[PT] BMS: charge pulse");
    } else {
        if (g_pt.soc_pct > 10) g_pt.soc_pct--;
        g_pt.cell_mv = (uint16_t)(3400 + g_pt.soc_pct * 8);
    }

    /* Temperature: rises slightly under load */
    g_pt.temp_c = (int8_t)(25 + (spd > 80 ? 8 : (spd > 40 ? 4 : 0)));

    pthread_mutex_unlock(&g_mtx);
}

/* ------------------------------------------------------------------ */
/* SOME/IP publisher thread                                             */
/* ------------------------------------------------------------------ */
static void *someip_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("[PT] socket"); return NULL; }
    int yes = 1; setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));

    struct sockaddr_in dst = { .sin_family=AF_INET,
        .sin_port=htons(PT_PORT), .sin_addr.s_addr=inet_addr("192.168.14.1") };
    struct sockaddr_in bcast = { .sin_family=AF_INET,
        .sin_port=htons(PT_PORT), .sin_addr.s_addr=INADDR_BROADCAST };

    /* QNX RT timer — 500 ms */
    int chid = ChannelCreate(0);
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    struct sigevent sev; memset(&sev, 0, sizeof(sev));
    sev.sigev_notify   = SIGEV_PULSE;
    sev.sigev_coid     = coid;
    sev.sigev_code     = _PULSE_CODE_MINAVAIL;
    sev.sigev_priority = SIGEV_PULSE_PRIO_INHERIT;
    timer_t tid; timer_create(CLOCK_MONOTONIC, &sev, &tid);
    struct itimerspec its = {
        .it_interval = { .tv_sec=0, .tv_nsec=500000000L },
        .it_value    = { .tv_sec=0, .tv_nsec=500000000L },
    };
    timer_settime(tid, 0, &its, NULL);

    uint8_t pkt[SOMEIP_HDR_LEN + 8];
    uint8_t pl[8];
    uint16_t session = 0;
    uint32_t tick = 0;
    struct _pulse pulse;

    slog2f(g_slog, 0, SLOG2_INFO, "[PT] SOME/IP publisher (svc=0x0006, port=%d)", PT_PORT);

    while (1) {
        MsgReceivePulse(chid, &pulse, sizeof(pulse), NULL);
        session++; tick++;
        pt_tick(tick);

        pthread_mutex_lock(&g_mtx);

        /* BMS (0x8001) — soc(1) + cell_mv_hi_byte(1) + cell_mv_lo_byte(1) + temp(1) */
        pl[0] = g_pt.soc_pct;
        pl[1] = g_pt.cell_mv >> 8;
        pl[2] = g_pt.cell_mv & 0xFF;
        pl[3] = (uint8_t)g_pt.temp_c;
        build_someip(pkt, PT_SERVICE_ID, EV_BMS, pl, 4, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN+4, 0, (struct sockaddr*)&dst, sizeof(dst));
        sendto(sock, pkt, SOMEIP_HDR_LEN+4, 0, (struct sockaddr*)&bcast, sizeof(bcast));

        /* Motor (0x8002) — rpm(2) + torque(2) + regen(1) */
        pl[0] = g_pt.motor_rpm >> 8; pl[1] = g_pt.motor_rpm & 0xFF;
        pl[2] = (uint8_t)(g_pt.torque_nm >> 8); pl[3] = (uint8_t)(g_pt.torque_nm & 0xFF);
        pl[4] = g_pt.regen_pct;
        build_someip(pkt, PT_SERVICE_ID, EV_MOTOR, pl, 5, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN+5, 0, (struct sockaddr*)&dst, sizeof(dst));
        sendto(sock, pkt, SOMEIP_HDR_LEN+5, 0, (struct sockaddr*)&bcast, sizeof(bcast));

        /* Drivetrain (0x8003) — gear(1) + ready_flags(1) */
        pl[0] = g_pt.gear_pos; pl[1] = g_pt.ready_flags;
        build_someip(pkt, PT_SERVICE_ID, EV_DRIVETRAIN, pl, 2, session);
        sendto(sock, pkt, SOMEIP_HDR_LEN+2, 0, (struct sockaddr*)&dst, sizeof(dst));

        pthread_mutex_unlock(&g_mtx);
    }
    close(sock); return NULL;
}

/* ------------------------------------------------------------------ */
/* JSON snapshot server                                                 */
/* ------------------------------------------------------------------ */
static void *json_server_thread(void *arg)
{
    (void)arg;
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) return NULL;
    int yes = 1; setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in sa = { .sin_family=AF_INET,
        .sin_port=htons(PT_JSON_PORT), .sin_addr.s_addr=INADDR_ANY };
    if (bind(srv,(struct sockaddr*)&sa,sizeof(sa)) < 0) { close(srv); return NULL; }
    listen(srv, 4);
    slog2f(g_slog, 0, SLOG2_INFO, "[PT] JSON server on :%d", PT_JSON_PORT);
    char buf[256];
    while (1) {
        int cli = accept(srv, NULL, NULL);
        if (cli < 0) continue;
        recv(cli, buf, sizeof(buf)-1, 0);
        pthread_mutex_lock(&g_mtx);
        int n = snprintf(buf, sizeof(buf),
            "HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n"
            "{\"soc\":%u,\"cell_mv\":%u,\"temp_c\":%d,"
            "\"motor_rpm\":%u,\"torque_nm\":%d,\"regen_pct\":%u,"
            "\"gear\":%u,\"ready\":\"0x%02x\"}\n",
            g_pt.soc_pct, g_pt.cell_mv, g_pt.temp_c,
            g_pt.motor_rpm, g_pt.torque_nm, g_pt.regen_pct,
            g_pt.gear_pos, g_pt.ready_flags);
        pthread_mutex_unlock(&g_mtx);
        send(cli, buf, n, 0);
        close(cli);
    }
    close(srv); return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP-SD OfferService                                             */
/* ------------------------------------------------------------------ */
static void *sd_thread_pt(void *arg)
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
    printf("[SD-PT] announcing svc=0x0006 (Powertrain) port %d\n", PT_PORT);
    while (1) {
        memset(p,0,56);
        p[0]=0xFF;p[1]=0xFF;p[2]=0x81;p[3]=0x00;
        p[4]=0;p[5]=0;p[6]=0;p[7]=48;
        p[10]=(++session)>>8;p[11]=session&0xFF;
        p[12]=1;p[13]=1;p[14]=2;p[15]=0;
        p[23]=16; p[24]=1; p[27]=0x11;
        p[28]=PT_SERVICE_ID>>8;p[29]=PT_SERVICE_ID&0xFF;
        p[31]=1;p[32]=1;p[35]=5;p[39]=1;
        p[43]=12;p[45]=9;p[46]=4;
        memcpy(p+48,&my_ip,4);
        p[53]=0x11; /* UDP */
        p[54]=PT_PORT>>8;p[55]=PT_PORT&0xFF;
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
        .buffer_set_name = "opensdv_pt",
        .num_buffers = 1,
        .verbosity_level = SLOG2_INFO,
        .buffer_config[0] = { .buffer_name = "pt", .num_pages = 2 },
    };
    slog2_register(&cfg, &g_slog, 0);
    slog2f(g_slog, 0, SLOG2_INFO,
           "[PT] openSDV Powertrain starting (SOME/IP svc=0x0006, port=%d, 2 Hz)", PT_PORT);

    pthread_t t_sd, t_speed, t_someip, t_json;
    pthread_create(&t_sd,     NULL, sd_thread_pt,       NULL);
    pthread_create(&t_speed,  NULL, speed_sub_thread,   NULL);
    pthread_create(&t_someip, NULL, someip_thread,       NULL);
    pthread_create(&t_json,   NULL, json_server_thread,  NULL);

    pthread_join(t_someip, NULL);
    pthread_join(t_json,   NULL);
    pthread_join(t_speed,  NULL);
    pthread_join(t_sd,     NULL);
    return 0;
}
