/*
 * someip_recv.c — SOME-IP event notification decoder for the IC vECU.
 *
 * Frame layout expected (from QEMU socket-mcast netdev):
 *   [0-5]   Ethernet DST MAC
 *   [6-11]  Ethernet SRC MAC
 *   [12-13] EtherType (must be 0x0800 = IPv4)
 *   [14-33] IPv4 header (20 bytes, no options assumed)
 *     [23]  Protocol (must be 0x11 = UDP)
 *   [34-41] UDP header (8 bytes)
 *     [36-37] Destination port (must be 30490 = 0x772A)
 *   [42+]  SOME-IP header (16 bytes) + payload
 *     [42-43] Service ID (big-endian)
 *     [44-45] Event ID   (big-endian)
 *     [46-49] Length     (big-endian, includes bytes 50-57 + payload)
 *     [50-51] Client ID
 *     [52-53] Session ID
 *     [54]    Protocol version (0x01)
 *     [55]    Interface version
 *     [56]    Message type (0x02 = NOTIFICATION)
 *     [57]    Return code (0x00 = OK)
 *     [58+]  Payload
 */
#include "someip_recv.h"

/* Known SOME-IP service IDs (from someip_swc_stub.py) */
#define SVC_AUTOSAR_SWC  0x010Au
#define SVC_EV_STATUS    0x010Bu
#define SVC_V2X_CRYPTO   0x010Cu

#define SOMEIP_UDP_PORT  30490u
#define SOMEIP_MSG_NOTIFICATION 0x02u

/* Telltale bit assignments for SOME-IP-sourced events */
#define TELLTALE_SWC_FAULT  (1 << 9)
#define TELLTALE_V2X_ALERT  (1 << 10)

/* EV low-battery threshold (SoC %) */
#define EV_LOW_SOC_THRESHOLD 20u

static inline uint16_t be16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8u) | p[1]);
}

void SomeIp_DecodeFrame(const uint8_t *buf, uint16_t len, IcSignals *sig)
{
    if (!buf || !sig || len < 58u)
        return;

    /* ── Ethernet header ─────────────────────────────────────────────── */
    uint16_t ethertype = be16(buf + 12u);
    if (ethertype != 0x0800u)   /* IPv4 only */
        return;

    /* ── IPv4 header ─────────────────────────────────────────────────── */
    uint8_t ihl = (buf[14u] & 0x0Fu) * 4u;   /* header length in bytes */
    if (ihl < 20u || (uint16_t)(14u + ihl + 8u) > len)
        return;
    uint8_t protocol = buf[23u];
    if (protocol != 0x11u)      /* UDP only */
        return;

    /* ── UDP header ──────────────────────────────────────────────────── */
    uint16_t udp_off  = (uint16_t)(14u + ihl);
    uint16_t dst_port = be16(buf + udp_off + 2u);
    if (dst_port != SOMEIP_UDP_PORT)
        return;

    /* ── SOME-IP header ──────────────────────────────────────────────── */
    uint16_t si_off = (uint16_t)(udp_off + 8u);  /* SOME-IP starts after UDP */
    if ((uint16_t)(si_off + 16u) > len)
        return;

    uint16_t svc_id  = be16(buf + si_off);
    uint8_t  msg_type = buf[si_off + 14u];

    if (msg_type != SOMEIP_MSG_NOTIFICATION)
        return;

    uint16_t payload_off = (uint16_t)(si_off + 16u);
    uint16_t payload_len = (len > payload_off) ? (uint16_t)(len - payload_off) : 0u;

    if (payload_len < 1u)
        return;

    const uint8_t *pl = buf + payload_off;

    /* ── Dispatch on service ID ──────────────────────────────────────── */
    switch (svc_id) {

    case SVC_AUTOSAR_SWC:
        /* payload[0] = status (0=nominal, non-zero = fault) */
        if (pl[0] != 0u)
            sig->tt_mask |=  TELLTALE_SWC_FAULT;
        else
            sig->tt_mask &= ~TELLTALE_SWC_FAULT;
        sig->dirty = 1;
        break;

    case SVC_EV_STATUS:
        /* payload[0] = SoC%; map to fuel_low when battery is low */
        sig->fuel_low = (pl[0] < EV_LOW_SOC_THRESHOLD) ? 1 : 0;
        sig->dirty    = 1;
        break;

    case SVC_V2X_CRYPTO:
        /* payload[0] = status (0=OK, non-zero = alert) */
        if (pl[0] != 0u)
            sig->tt_mask |=  TELLTALE_V2X_ALERT;
        else
            sig->tt_mask &= ~TELLTALE_V2X_ALERT;
        sig->dirty = 1;
        break;

    default:
        break;
    }
}
