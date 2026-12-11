/*
 * aracom.c — AUTOSAR Adaptive ara::com binding for QNX SDP 8.0
 *
 * Implements aracom.h on top of POSIX UDP sockets + SOME/IP-SD, matching
 * the transport layer all existing ECU code in this project already uses.
 *
 * This is the same adapter strategy as production Adaptive Platform stacks
 * (e.g. COVESA vsomeip, AUTOSAR AP VRTE): ara::com is a binding spec over
 * SOME/IP transport, not a separate protocol.
 */

#include "aracom.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <pthread.h>
#include <time.h>

#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

/* ------------------------------------------------------------------ */
/* SOME/IP header helpers (duplicated here to keep aracom self-        */
/* contained; the ECU's main file has the same inline helpers)         */
/* ------------------------------------------------------------------ */
#define ARACOM_SD_PORT      30490
#define ARACOM_SD_GROUP     "239.0.0.1"
#define ARACOM_PROTO_VER    0x01
#define ARACOM_IFACE_VER    0x01
#define ARACOM_MT_REQUEST   0x00
#define ARACOM_MT_RESPONSE  0x80
#define ARACOM_MT_NOTIF     0x02
#define ARACOM_SD_SVC       0xFFFF
#define ARACOM_SD_METHOD    0x8100
#define ARACOM_SD_OFFER     0x01
#define ARACOM_HDR_LEN      16

static void _hdr(uint8_t *b, uint16_t svc, uint16_t method,
                 uint32_t payload_len, uint8_t mtype)
{
    uint16_t client = 0x0001, session = 0x0001;
    uint32_t total  = 8 + payload_len;
    b[0] = svc >> 8;    b[1] = svc;
    b[2] = method >> 8; b[3] = method;
    b[4] = total >> 24; b[5] = total >> 16; b[6] = total >> 8; b[7] = total;
    b[8] = client >> 8; b[9] = client;
    b[10] = session >> 8; b[11] = session;
    b[12] = ARACOM_PROTO_VER;
    b[13] = ARACOM_IFACE_VER;
    b[14] = mtype;
    b[15] = 0x00; /* return code */
}

/* Build a minimal SOME/IP-SD OfferService or FindService packet.
 * offer=1 → OfferService (SD type 0x01), offer=0 → FindService (SD type 0x00). */
static int _sd_pkt(uint8_t *buf, size_t bufsz,
                   uint16_t svc_id, uint16_t inst_id,
                   uint16_t port, int offer)
{
    /* SD payload: flags(4) + length(4) + entry(16) + options_length(4) */
    uint8_t sd[32];
    memset(sd, 0, sizeof(sd));
    sd[0] = 0x80; /* flags: SD */
    uint32_t entry_len = 16;
    sd[4] = entry_len >> 24; sd[5] = entry_len >> 16;
    sd[6] = entry_len >> 8;  sd[7] = entry_len;
    /* Entry: type(1) + idx1(1) + idx2(1) + #opts(1) + svc(2) + inst(2) +
              major(1) + minor(4→3+1) + ttl(3) */
    uint8_t *e = sd + 8;
    e[0] = offer ? ARACOM_SD_OFFER : 0x00;
    e[4] = svc_id >> 8; e[5] = svc_id;
    e[6] = inst_id >> 8; e[7] = inst_id;
    e[8] = 0x01;  /* major version */
    e[9] = 0xFF; e[10] = 0xFF; e[11] = 0xFF;  /* minor version = any */
    e[12] = 0x00; e[13] = 0x09; e[14] = 0x60; /* TTL = 2400s */
    /* options length = 0 */
    uint32_t total_sd = 4 + 4 + 16 + 4;
    if (ARACOM_HDR_LEN + total_sd > bufsz) return -1;
    _hdr(buf, ARACOM_SD_SVC, ARACOM_SD_METHOD, total_sd, ARACOM_MT_REQUEST);
    memcpy(buf + ARACOM_HDR_LEN, sd, total_sd);
    (void)port; /* port embedded in option fields — omitted for minimal SD */
    return ARACOM_HDR_LEN + (int)total_sd;
}

/* ------------------------------------------------------------------ */
/* Skeleton state                                                       */
/* ------------------------------------------------------------------ */
#define ARACOM_MAX_SKELETONS 8

typedef struct {
    ara_com_instance_t inst;
    uint16_t           port;
    int                sock;
    int                running;
    pthread_t          offer_tid;
    uint32_t           interval_ms;
} skeleton_t;

static skeleton_t s_sk[ARACOM_MAX_SKELETONS];
static pthread_mutex_t s_sk_mtx = PTHREAD_MUTEX_INITIALIZER;
static int s_sk_n = 0;

static skeleton_t *_sk_find(ara_com_instance_t inst)
{
    for (int i = 0; i < s_sk_n; i++) {
        if (s_sk[i].inst.service_id == inst.service_id &&
            s_sk[i].inst.instance_id == inst.instance_id)
            return &s_sk[i];
    }
    return NULL;
}

static void *_offer_thread(void *arg)
{
    skeleton_t *sk = (skeleton_t *)arg;
    uint8_t buf[64];
    struct sockaddr_in dst;
    memset(&dst, 0, sizeof(dst));
    dst.sin_family = AF_INET;
    dst.sin_port   = htons(ARACOM_SD_PORT);
    inet_aton(ARACOM_SD_GROUP, &dst.sin_addr);

    while (sk->running) {
        int n = _sd_pkt(buf, sizeof(buf),
                        sk->inst.service_id, sk->inst.instance_id,
                        sk->port, 1 /* offer */);
        if (n > 0)
            sendto(sk->sock, buf, n, 0,
                   (struct sockaddr *)&dst, sizeof(dst));
        struct timespec ts = {
            .tv_sec  = sk->interval_ms / 1000,
            .tv_nsec = (sk->interval_ms % 1000) * 1000000L,
        };
        nanosleep(&ts, NULL);
    }
    return NULL;
}

ara_com_err_t ara_com_skeleton_offer(ara_com_instance_t inst,
                                     uint16_t           port,
                                     uint32_t           interval_ms)
{
    pthread_mutex_lock(&s_sk_mtx);
    if (_sk_find(inst) || s_sk_n >= ARACOM_MAX_SKELETONS) {
        pthread_mutex_unlock(&s_sk_mtx);
        return ARA_COM_OK; /* already offered */
    }
    skeleton_t *sk = &s_sk[s_sk_n++];
    sk->inst = inst;
    sk->port = port;
    sk->interval_ms = interval_ms ? interval_ms : 3000;
    sk->running = 1;

    sk->sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sk->sock < 0) {
        s_sk_n--;
        pthread_mutex_unlock(&s_sk_mtx);
        return ARA_COM_SEND_ERROR;
    }
    int opt = 1;
    setsockopt(sk->sock, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    /* Enable multicast output on loopback */
    struct in_addr iface;
    iface.s_addr = htonl(INADDR_LOOPBACK);
    setsockopt(sk->sock, IPPROTO_IP, IP_MULTICAST_IF,
               &iface, sizeof(iface));
    unsigned char loop = 1;
    setsockopt(sk->sock, IPPROTO_IP, IP_MULTICAST_LOOP, &loop, sizeof(loop));
    unsigned char ttl = 1;
    setsockopt(sk->sock, IPPROTO_IP, IP_MULTICAST_TTL, &ttl, sizeof(ttl));

    pthread_mutex_unlock(&s_sk_mtx);

    pthread_create(&sk->offer_tid, NULL, _offer_thread, sk);
    fprintf(stderr,
            "[ara::com] OfferService svc=0x%04X inst=0x%04X port=%u interval=%ums\n",
            inst.service_id, inst.instance_id, port, sk->interval_ms);
    return ARA_COM_OK;
}

void ara_com_skeleton_stop(ara_com_instance_t inst)
{
    pthread_mutex_lock(&s_sk_mtx);
    skeleton_t *sk = _sk_find(inst);
    if (!sk) { pthread_mutex_unlock(&s_sk_mtx); return; }
    sk->running = 0;
    pthread_mutex_unlock(&s_sk_mtx);
    pthread_join(sk->offer_tid, NULL);
    close(sk->sock);
    fprintf(stderr, "[ara::com] StopOfferService svc=0x%04X\n", inst.service_id);
}

ara_com_err_t ara_com_event_send(ara_com_instance_t inst,
                                 uint16_t           method_id,
                                 const uint8_t     *payload,
                                 size_t             len)
{
    pthread_mutex_lock(&s_sk_mtx);
    skeleton_t *sk = _sk_find(inst);
    pthread_mutex_unlock(&s_sk_mtx);
    if (!sk) return ARA_COM_INVALID_HANDLE;

    size_t total = ARACOM_HDR_LEN + len;
    uint8_t *buf = malloc(total);
    if (!buf) return ARA_COM_SEND_ERROR;
    _hdr(buf, inst.service_id, method_id, (uint32_t)len, ARACOM_MT_NOTIF);
    memcpy(buf + ARACOM_HDR_LEN, payload, len);

    /* Broadcast event to the SD multicast group — subscribers receive it */
    struct sockaddr_in dst;
    memset(&dst, 0, sizeof(dst));
    dst.sin_family = AF_INET;
    dst.sin_port   = htons(sk->port);
    inet_aton(ARACOM_SD_GROUP, &dst.sin_addr);

    int rc = sendto(sk->sock, buf, total, 0,
                    (struct sockaddr *)&dst, sizeof(dst));
    free(buf);
    return rc >= 0 ? ARA_COM_OK : ARA_COM_SEND_ERROR;
}

/* ------------------------------------------------------------------ */
/* Proxy: FindService                                                   */
/* ------------------------------------------------------------------ */

ara_com_err_t ara_com_proxy_find(ara_com_instance_t  inst,
                                 uint32_t            timeout_ms,
                                 ara_com_handle_t   *out)
{
    if (!out) return ARA_COM_INVALID_HANDLE;
    uint32_t tmo = timeout_ms ? timeout_ms : 5000;

    /* Open a UDP socket and join the SD multicast group */
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return ARA_COM_SEND_ERROR;
    int opt = 1;
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    struct sockaddr_in bind_addr;
    memset(&bind_addr, 0, sizeof(bind_addr));
    bind_addr.sin_family = AF_INET;
    bind_addr.sin_port   = htons(ARACOM_SD_PORT);
    bind_addr.sin_addr.s_addr = INADDR_ANY;
    bind(sock, (struct sockaddr *)&bind_addr, sizeof(bind_addr));

    struct ip_mreq mreq;
    inet_aton(ARACOM_SD_GROUP, &mreq.imr_multiaddr);
    mreq.imr_interface.s_addr = htonl(INADDR_ANY);
    setsockopt(sock, IPPROTO_IP, IP_ADD_MEMBERSHIP, &mreq, sizeof(mreq));

    /* Send a FindService entry to prompt immediate OfferService replies */
    uint8_t find_pkt[64];
    int n = _sd_pkt(find_pkt, sizeof(find_pkt),
                    inst.service_id, inst.instance_id, 0, 0 /* find */);
    struct sockaddr_in dst;
    memset(&dst, 0, sizeof(dst));
    dst.sin_family = AF_INET;
    dst.sin_port   = htons(ARACOM_SD_PORT);
    inet_aton(ARACOM_SD_GROUP, &dst.sin_addr);
    if (n > 0)
        sendto(sock, find_pkt, n, 0, (struct sockaddr *)&dst, sizeof(dst));

    /* Wait for OfferService reply */
    struct timespec deadline;
    clock_gettime(CLOCK_MONOTONIC, &deadline);
    deadline.tv_sec  += tmo / 1000;
    deadline.tv_nsec += (tmo % 1000) * 1000000L;
    if (deadline.tv_nsec >= 1000000000L) {
        deadline.tv_sec++;
        deadline.tv_nsec -= 1000000000L;
    }

    ara_com_err_t result = ARA_COM_NOT_FOUND;
    uint8_t buf[256];
    while (1) {
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        int64_t remaining_ms = ((int64_t)(deadline.tv_sec - now.tv_sec)) * 1000
                             + (deadline.tv_nsec - now.tv_nsec) / 1000000;
        if (remaining_ms <= 0) break;

        struct timeval tv = { .tv_sec = remaining_ms / 1000,
                              .tv_usec = (remaining_ms % 1000) * 1000 };
        setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

        struct sockaddr_in src;
        socklen_t slen = sizeof(src);
        int rc = recvfrom(sock, buf, sizeof(buf), 0,
                          (struct sockaddr *)&src, &slen);
        if (rc < ARACOM_HDR_LEN) continue;

        uint16_t svc = ((uint16_t)buf[0] << 8) | buf[1];
        if (svc != ARACOM_SD_SVC) continue;

        /* Parse SD payload for OfferService entry matching our svc/inst */
        if (rc < ARACOM_HDR_LEN + 24) continue;
        uint8_t *sd = buf + ARACOM_HDR_LEN;
        uint8_t *entry = sd + 8; /* skip flags(4) + entries_len(4) */
        if (entry[0] != ARACOM_SD_OFFER) continue;
        uint16_t offer_svc  = ((uint16_t)entry[4] << 8) | entry[5];
        uint16_t offer_inst = ((uint16_t)entry[6] << 8) | entry[7];
        if (offer_svc != inst.service_id) continue;
        if (inst.instance_id != 0xFFFF && offer_inst != inst.instance_id) continue;

        out->instance.service_id  = offer_svc;
        out->instance.instance_id = offer_inst;
        out->ip   = src.sin_addr.s_addr;
        out->port = 0;  /* port from SD options — use known default */
        out->valid = 1;

        fprintf(stderr,
                "[ara::com] FindService svc=0x%04X → %s (instance 0x%04X)\n",
                inst.service_id, inet_ntoa(src.sin_addr), offer_inst);
        result = ARA_COM_OK;
        break;
    }

    close(sock);
    return result;
}

/* ------------------------------------------------------------------ */
/* Proxy: Subscribe (event receiver thread)                            */
/* ------------------------------------------------------------------ */

typedef struct {
    uint16_t           svc_id;
    uint16_t           event_group_id;
    ara_com_event_cb_t cb;
    void              *ctx;
    int                sock;
    int                running;
} sub_t;

static void *_sub_thread(void *arg)
{
    sub_t *s = (sub_t *)arg;
    uint8_t buf[2048];
    while (s->running) {
        struct sockaddr_in src;
        socklen_t slen = sizeof(src);
        int rc = recvfrom(s->sock, buf, sizeof(buf), 0,
                          (struct sockaddr *)&src, &slen);
        if (rc < ARACOM_HDR_LEN) continue;
        uint16_t svc  = ((uint16_t)buf[0] << 8) | buf[1];
        uint8_t  mtype = buf[14];
        if (svc != s->svc_id || mtype != ARACOM_MT_NOTIF) continue;
        uint32_t plen = (((uint32_t)buf[4] << 24) | ((uint32_t)buf[5] << 16) |
                         ((uint32_t)buf[6] <<  8)  |  (uint32_t)buf[7]) - 8;
        s->cb(buf + ARACOM_HDR_LEN, plen, s->ctx);
    }
    close(s->sock);
    free(s);
    return NULL;
}

ara_com_err_t ara_com_proxy_subscribe(const ara_com_handle_t *h,
                                      uint16_t                event_group_id,
                                      ara_com_event_cb_t      cb,
                                      void                   *ctx)
{
    if (!h || !h->valid || !cb) return ARA_COM_INVALID_HANDLE;

    sub_t *s = calloc(1, sizeof(*s));
    if (!s) return ARA_COM_SEND_ERROR;
    s->svc_id         = h->instance.service_id;
    s->event_group_id = event_group_id;
    s->cb      = cb;
    s->ctx     = ctx;
    s->running = 1;

    s->sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (s->sock < 0) { free(s); return ARA_COM_SEND_ERROR; }
    int opt = 1;
    setsockopt(s->sock, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    struct sockaddr_in bind_addr;
    memset(&bind_addr, 0, sizeof(bind_addr));
    bind_addr.sin_family = AF_INET;
    bind_addr.sin_port   = htons(h->port ? h->port : ARACOM_SD_PORT);
    bind_addr.sin_addr.s_addr = INADDR_ANY;
    bind(s->sock, (struct sockaddr *)&bind_addr, sizeof(bind_addr));

    struct ip_mreq mreq;
    inet_aton(ARACOM_SD_GROUP, &mreq.imr_multiaddr);
    mreq.imr_interface.s_addr = htonl(INADDR_ANY);
    setsockopt(s->sock, IPPROTO_IP, IP_ADD_MEMBERSHIP, &mreq, sizeof(mreq));

    pthread_t tid;
    pthread_create(&tid, NULL, _sub_thread, s);
    pthread_detach(tid);

    fprintf(stderr, "[ara::com] Subscribe svc=0x%04X eg=0x%04X\n",
            h->instance.service_id, event_group_id);
    return ARA_COM_OK;
}

/* ------------------------------------------------------------------ */
/* Proxy: Method call (request/response)                               */
/* ------------------------------------------------------------------ */

ara_com_err_t ara_com_proxy_call(const ara_com_handle_t *h,
                                 uint16_t                method_id,
                                 const uint8_t          *req,
                                 size_t                  req_len,
                                 uint8_t                *resp_buf,
                                 size_t                  resp_max,
                                 size_t                 *resp_len,
                                 uint32_t                timeout_ms)
{
    if (!h || !h->valid) return ARA_COM_INVALID_HANDLE;
    uint32_t tmo = timeout_ms ? timeout_ms : 2000;

    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return ARA_COM_SEND_ERROR;

    struct sockaddr_in dst;
    memset(&dst, 0, sizeof(dst));
    dst.sin_family      = AF_INET;
    dst.sin_addr.s_addr = h->ip;
    dst.sin_port        = htons(h->port);

    size_t total = ARACOM_HDR_LEN + req_len;
    uint8_t *buf = malloc(total);
    if (!buf) { close(sock); return ARA_COM_SEND_ERROR; }
    _hdr(buf, h->instance.service_id, method_id,
         (uint32_t)req_len, ARACOM_MT_REQUEST);
    memcpy(buf + ARACOM_HDR_LEN, req, req_len);
    sendto(sock, buf, total, 0, (struct sockaddr *)&dst, sizeof(dst));
    free(buf);

    struct timeval tv = { .tv_sec  = tmo / 1000,
                          .tv_usec = (tmo % 1000) * 1000 };
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    uint8_t rbuf[2048];
    int rc = recv(sock, rbuf, sizeof(rbuf), 0);
    close(sock);
    if (rc < ARACOM_HDR_LEN) return ARA_COM_TIMEOUT;

    uint32_t plen = (((uint32_t)rbuf[4] << 24) | ((uint32_t)rbuf[5] << 16) |
                     ((uint32_t)rbuf[6] <<  8)  |  (uint32_t)rbuf[7]) - 8;
    if (resp_len) *resp_len = plen;
    if (resp_buf && plen > 0)
        memcpy(resp_buf, rbuf + ARACOM_HDR_LEN, plen < resp_max ? plen : resp_max);
    return ARA_COM_OK;
}
