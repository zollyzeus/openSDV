/*
 * linux_bcm_ecu.c — Body/BCM ECU daemon for UDOO Neo Full (Linux, ARM Cortex-A9)
 *
 * Build (on host):
 *   arm-linux-gnueabihf-gcc -O2 -pthread -Wall -o linux_bcm_ecu linux_bcm_ecu.c
 * Deploy:
 *   scp linux_bcm_ecu udoo@<UDOO_IP>:/opt/hil/bin/
 * Run on UDOO Neo:
 *   /opt/hil/bin/linux_bcm_ecu
 *
 * SOME/IP events → multicast 239.0.0.1:30504 every 100ms (3 event types)
 * SOME/IP-SD OfferService → 239.192.255.253:30490 every 3s
 * DoIP TCP server on :13401 for UDS diagnostics from openSDV
 *
 * Interactive keys (stdin, raw mode):
 *   d = toggle door open    l = toggle left turn     r = toggle right turn
 *   f = toggle fuel low     h = toggle high beam     t = cycle telltales
 *   s = toggle seatbelt     n = cycle nav mode        q = quit
 */

#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <termios.h>
#include <unistd.h>

/* ── SOME/IP constants ──────────────────────────────────────────────────── */
#define SOMEIP_BCM_SVC_ID    0x0004u
#define SOMEIP_BCM_EV_HMI    0x8001u   /* IC_HMI_Status: door/turn/beam/music/eco/nav */
#define SOMEIP_BCM_EV_TT     0x8002u   /* TelltalesMask: 11-bit tt_mask */
#define SOMEIP_BCM_EV_SAFETY 0x8003u   /* SafetyPack: seatbelt + door details */

#define SOMEIP_EVENT_PORT    30504u
#define SOMEIP_SD_PORT       30490u
#define SOMEIP_SD_MCAST      "239.192.255.253"
#define SOMEIP_EV_MCAST      "239.0.0.1"

/* ── BCM volatile state (written by main, read by sender thread) ─────────── */
static volatile uint8_t  g_door_open   = 0;
static volatile uint8_t  g_fuel_low    = 0;
static volatile uint8_t  g_left_turn   = 0;
static volatile uint8_t  g_right_turn  = 0;
static volatile uint8_t  g_high_beam   = 0;
static volatile uint8_t  g_music_on    = 1;
static volatile uint8_t  g_eco_on      = 1;
static volatile uint8_t  g_nav_mode    = 0xFu;  /* 0xF = don't override IC nav_mode */
static volatile uint16_t g_tt_mask     = 0;
static volatile uint8_t  g_sbelt_drv   = 1;     /* 1 = buckled */
static volatile uint8_t  g_sbelt_pass  = 1;

/* ── SOME/IP header helpers ─────────────────────────────────────────────── */
static void put_be16(uint8_t *p, uint16_t v) { p[0] = v >> 8u; p[1] = v & 0xFFu; }
static void put_be32(uint8_t *p, uint32_t v) {
    p[0] = (v >> 24u) & 0xFFu; p[1] = (v >> 16u) & 0xFFu;
    p[2] = (v >>  8u) & 0xFFu; p[3] =  v         & 0xFFu;
}

/* Returns header bytes written (always 16). plen = payload length. */
static int build_someip_hdr(uint8_t *buf, uint16_t svc, uint16_t method,
                             uint16_t session, uint8_t iface_ver, uint16_t plen)
{
    put_be16(buf + 0, svc);
    put_be16(buf + 2, method);
    put_be32(buf + 4, (uint32_t)(8u + plen));  /* length = tail header (8B) + payload */
    put_be16(buf + 8,  0x0000u);               /* client id */
    put_be16(buf + 10, session);
    buf[12] = 0x01u;   /* protocol version */
    buf[13] = iface_ver;
    buf[14] = 0x02u;   /* NOTIFICATION */
    buf[15] = 0x00u;   /* E_OK */
    return 16;
}

/* ── Payload builders ───────────────────────────────────────────────────── */

/* IC_HMI_Status payload: 8 bytes matching DBC ID 560 (little-endian Intel).
 *   byte0 bit0=DoorOpen bit1=FuelLow bit2=LeftTurn bit3=RightTurn
 *          bit4=HighBeam bit5=MusicOn bit6=EcoOn
 *   byte1 bits[0:4] = NavMode (0xF = auto/don't override)
 */
static int build_hmi_payload(uint8_t *p)
{
    memset(p, 0, 8);
    p[0] = (uint8_t)(
               (g_door_open  & 1u)        |
               ((g_fuel_low  & 1u) << 1u) |
               ((g_left_turn & 1u) << 2u) |
               ((g_right_turn& 1u) << 3u) |
               ((g_high_beam & 1u) << 4u) |
               ((g_music_on  & 1u) << 5u) |
               ((g_eco_on    & 1u) << 6u));
    p[1] = g_nav_mode & 0x0Fu;
    return 8;
}

/* TelltalesMask payload: 4 bytes, 11-bit mask in bytes 0-1 LE. */
static int build_tt_payload(uint8_t *p)
{
    memset(p, 0, 4);
    p[0] = (uint8_t)( g_tt_mask        & 0xFFu);
    p[1] = (uint8_t)((g_tt_mask >> 8u) & 0x07u);
    return 4;
}

/* SafetyPack payload: byte0 = seatbelt (bit0=driver, bit1=pass),
 *                     byte1 = door details (bit0=door_fl) */
static int build_safety_payload(uint8_t *p)
{
    memset(p, 0, 8);
    p[0] = (uint8_t)((g_sbelt_drv & 1u) | ((g_sbelt_pass & 1u) << 1u));
    p[1] = (uint8_t)(g_door_open & 1u);  /* front-left door = same as door_open */
    return 8;
}

/* ── SOME/IP-SD OfferService ────────────────────────────────────────────── */
static void send_offer_service(int sd_sock, uint16_t session)
{
    /* SD payload: flags(4B) + entries_len(4B) + 1 entry(16B) + opts_len(4B) = 28B */
    uint8_t buf[16 + 28];
    memset(buf, 0, sizeof(buf));

    build_someip_hdr(buf, 0xFFFFu, 0x8100u, session, 0x01u, 28u);

    uint8_t *sd = buf + 16;
    sd[0] = 0xC0u;                    /* reboot flag + unicast flag */
    put_be32(sd + 4, 16u);            /* entries array length = 16 */

    uint8_t *e = sd + 8;
    e[0]  = 0x01u;                    /* type = OfferService */
    e[1]  = e[2] = e[3] = 0x00u;
    put_be16(e + 4, SOMEIP_BCM_SVC_ID);
    put_be16(e + 6, 0x0001u);         /* instance id */
    e[8]  = 0x01u;                    /* major version */
    e[9]  = 0x00u;                    /* TTL high byte */
    e[10] = 0x00u;
    e[11] = 0x03u;                    /* TTL = 3s */
    put_be32(e + 12, 0x00000001u);    /* minor version */
    /* options array length = 0 */
    put_be32(sd + 24, 0u);

    struct sockaddr_in dst = {0};
    dst.sin_family = AF_INET;
    dst.sin_port   = htons(SOMEIP_SD_PORT);
    inet_pton(AF_INET, SOMEIP_SD_MCAST, &dst.sin_addr);
    sendto(sd_sock, buf, sizeof(buf), 0, (struct sockaddr *)&dst, sizeof(dst));
}

/* ── SOME/IP event sender thread (100ms cycle) ──────────────────────────── */
static void *sender_thread(void *arg)
{
    (void)arg;

    int ev_sock = socket(AF_INET, SOCK_DGRAM, 0);
    int sd_sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (ev_sock < 0 || sd_sock < 0) { perror("[sender] socket"); return NULL; }

    uint8_t ttl = 1u;
    setsockopt(ev_sock, IPPROTO_IP, IP_MULTICAST_TTL, &ttl, sizeof(ttl));
    setsockopt(sd_sock, IPPROTO_IP, IP_MULTICAST_TTL, &ttl, sizeof(ttl));

    struct sockaddr_in ev_dst = {0};
    ev_dst.sin_family = AF_INET;
    ev_dst.sin_port   = htons(SOMEIP_EVENT_PORT);
    inet_pton(AF_INET, SOMEIP_EV_MCAST, &ev_dst.sin_addr);

    uint16_t session = 1u;
    uint32_t tick    = 0u;

    while (1) {
        uint8_t buf[64];
        uint8_t pl[16];
        int plen, hlen;

        /* IC_HMI_Status */
        plen = build_hmi_payload(pl);
        hlen = build_someip_hdr(buf, SOMEIP_BCM_SVC_ID, SOMEIP_BCM_EV_HMI,
                                 session++, 0x01u, (uint16_t)plen);
        memcpy(buf + hlen, pl, (size_t)plen);
        sendto(ev_sock, buf, (size_t)(hlen + plen), 0,
               (struct sockaddr *)&ev_dst, sizeof(ev_dst));

        /* TelltalesMask */
        plen = build_tt_payload(pl);
        hlen = build_someip_hdr(buf, SOMEIP_BCM_SVC_ID, SOMEIP_BCM_EV_TT,
                                 session++, 0x01u, (uint16_t)plen);
        memcpy(buf + hlen, pl, (size_t)plen);
        sendto(ev_sock, buf, (size_t)(hlen + plen), 0,
               (struct sockaddr *)&ev_dst, sizeof(ev_dst));

        /* SafetyPack */
        plen = build_safety_payload(pl);
        hlen = build_someip_hdr(buf, SOMEIP_BCM_SVC_ID, SOMEIP_BCM_EV_SAFETY,
                                 session++, 0x01u, (uint16_t)plen);
        memcpy(buf + hlen, pl, (size_t)plen);
        sendto(ev_sock, buf, (size_t)(hlen + plen), 0,
               (struct sockaddr *)&ev_dst, sizeof(ev_dst));

        /* SD OfferService every 3s (30 × 100ms ticks) */
        if (tick % 30u == 0u)
            send_offer_service(sd_sock, session++);

        ++tick;
        usleep(100000u);  /* 100ms event cycle = 10 Hz */
    }
    close(ev_sock);
    close(sd_sock);
    return NULL;
}

/* ── Minimal DoIP TCP server on :13401 ──────────────────────────────────── */
static void *doip_thread(void *arg)
{
    (void)arg;
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) return NULL;
    int yes = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in sa = {0};
    sa.sin_family = AF_INET;
    sa.sin_port   = htons(13401u);
    sa.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(srv, (struct sockaddr *)&sa, sizeof(sa)) < 0) { close(srv); return NULL; }
    listen(srv, 2);
    printf("[doip]  BCM ECU listening on :13401\n");

    while (1) {
        int cl = accept(srv, NULL, NULL);
        if (cl < 0) continue;
        uint8_t buf[256];
        ssize_t n;
        while ((n = recv(cl, buf, sizeof(buf), 0)) > 0) {
            if (n < 8) continue;
            uint16_t pt = (uint16_t)(((uint16_t)buf[2] << 8u) | buf[3]);
            if (pt == 0x0005u) {                     /* routing activation */
                uint8_t rsp[13] = {0x02,0xFD,0x00,0x06,0,0,0,5, 0,1, 0,2, 0x10};
                send(cl, rsp, sizeof(rsp), 0);
            } else if (pt == 0x8001u && n >= 13) {   /* UDS diagnostic request */
                uint8_t sid = buf[12];
                if (sid == 0x3Eu) {                  /* TesterPresent → positive */
                    uint8_t r[9] = {0x02,0xFD,0x80,0x01,0,0,0,1, 0x7Eu};
                    send(cl, r, sizeof(r), 0);
                } else if (sid == 0x22u && n >= 15) { /* ReadDataByIdentifier */
                    uint16_t did = (uint16_t)(((uint16_t)buf[13]<<8u)|buf[14]);
                    if (did == 0x0201u) {             /* DID 0x0201 = BCM status */
                        uint8_t r[12] = {0x02,0xFD,0x80,0x01,0,0,0,4,
                                         0x62u, 0x02u, 0x01u, 0x00u};
                        r[11] = (uint8_t)(
                            (g_door_open & 1u) |
                            ((g_left_turn & 1u) << 1u) |
                            ((g_right_turn & 1u) << 2u));
                        send(cl, r, sizeof(r), 0);
                    } else {
                        uint8_t r[10] = {0x02,0xFD,0x80,0x01,0,0,0,3,0x7Fu,0x31u};
                        send(cl, r, sizeof(r), 0);    /* NRC requestOutOfRange */
                    }
                }
            }
        }
        close(cl);
    }
    close(srv);
    return NULL;
}

/* ── Terminal raw mode for single-keypress input ────────────────────────── */
static struct termios g_orig_termios;
static void restore_terminal(void) { tcsetattr(STDIN_FILENO, TCSANOW, &g_orig_termios); }

static void set_raw_mode(void)
{
    tcgetattr(STDIN_FILENO, &g_orig_termios);
    atexit(restore_terminal);
    struct termios raw = g_orig_termios;
    raw.c_lflag &= (tcflag_t)~(ICANON | ECHO);
    raw.c_cc[VMIN]  = 0;
    raw.c_cc[VTIME] = 1;   /* 100ms read timeout */
    tcsetattr(STDIN_FILENO, TCSANOW, &raw);
}

static const char *NAV_NAMES[] = {"straight","left","right","roundabout","uturn","merge","--","--","--","--","--","--","--","--","--","auto"};

static void print_state(void)
{
    printf("\r\033[K[BCM] door=%d fuel=%d L=%d R=%d beam=%d tt=0x%03x sbelt=%d/%d nav=%s\n",
           g_door_open, g_fuel_low, g_left_turn, g_right_turn, g_high_beam,
           g_tt_mask, g_sbelt_drv, g_sbelt_pass, NAV_NAMES[g_nav_mode & 0xFu]);
    printf("Keys: d=door  l=left  r=right  f=fuel  h=hi-beam  t=telltales  s=seatbelt  n=nav  q=quit\n");
    fflush(stdout);
}

int main(void)
{
    printf("openSDV BCM ECU — UDOO Neo Full (svc 0x%04X)\n", SOMEIP_BCM_SVC_ID);
    printf("SOME/IP events → %s:%u  |  SD → %s:%u  |  DoIP → :13401\n\n",
           SOMEIP_EV_MCAST, SOMEIP_EVENT_PORT, SOMEIP_SD_MCAST, SOMEIP_SD_PORT);

    pthread_t t_sender, t_doip;
    pthread_create(&t_sender, NULL, sender_thread, NULL);
    pthread_create(&t_doip,   NULL, doip_thread,   NULL);

    set_raw_mode();
    print_state();

    int c;
    while ((c = getchar()) != 'q') {
        if (c == EOF || c < 0) { usleep(50000u); continue; }
        switch (c) {
        case 'd': g_door_open  ^= 1u;                       break;
        case 'l': g_left_turn  ^= 1u; g_right_turn = 0u;   break;
        case 'r': g_right_turn ^= 1u; g_left_turn  = 0u;   break;
        case 'f': g_fuel_low   ^= 1u;                       break;
        case 'h': g_high_beam  ^= 1u;                       break;
        case 't': g_tt_mask = (uint16_t)(g_tt_mask ? 0u : 0x7FFu); break;
        case 's': g_sbelt_drv  ^= 1u;                       break;
        case 'n': g_nav_mode = (uint8_t)((g_nav_mode >= 5u) ? 0xFu : g_nav_mode + 1u); break;
        default: continue;
        }
        print_state();
    }

    printf("\n[BCM] ECU stopped.\n");
    return 0;
}
