/*
 * aracom.h — AUTOSAR Adaptive ara::com binding for QNX SDP 8.0
 *
 * Provides an ara::com-style C API (Proxy + Skeleton) on top of the existing
 * SOME/IP-SD transport already in qnx_cruise_ecu.c.  Production ara::com
 * implementations are also layered over SOME/IP — this is the same adapter
 * pattern, constrained to QNX's POSIX socket layer.
 *
 * API subset implemented (from AUTOSAR AP SWS_CM):
 *   Skeleton:  ara_com_skeleton_offer()   — SWS_CM_00135 OfferService
 *              ara_com_skeleton_stop()    — SWS_CM_00111 StopOfferService
 *              ara_com_event_send()       — SWS_CM_00193 event Fire-and-Forget
 *   Proxy:     ara_com_proxy_find()       — SWS_CM_00122 FindService (blocking)
 *              ara_com_proxy_subscribe()  — SWS_CM_00141 Subscribe to EventGroup
 *              ara_com_proxy_call()       — SWS_CM_00196 Method request/response
 *
 * InstanceIdentifier: service_id (uint16) + instance_id (uint16, default 0x0001).
 * Transport: SOME/IP UDP unicast + SOME/IP-SD multicast on 239.0.0.1:30490.
 */

#ifndef ARACOM_H
#define ARACOM_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ------------------------------------------------------------------ */
/* Types                                                               */
/* ------------------------------------------------------------------ */

/* ara::com InstanceIdentifier — maps to SOME/IP service_id + instance */
typedef struct {
    uint16_t service_id;
    uint16_t instance_id;   /* 0x0001 = default instance */
} ara_com_instance_t;

/* Handle returned by ara_com_proxy_find() */
typedef struct {
    ara_com_instance_t instance;
    uint32_t           ip;    /* network byte order */
    uint16_t           port;
    int                valid;
} ara_com_handle_t;

/* Event callback — called from the subscriber receive thread.
 * payload/len are the raw SOME/IP event payload bytes. */
typedef void (*ara_com_event_cb_t)(const uint8_t *payload, size_t len, void *ctx);

/* Return codes (ara::com ErrorCode subset) */
typedef enum {
    ARA_COM_OK             = 0,
    ARA_COM_NOT_FOUND      = 1,   /* FindService timed out */
    ARA_COM_SEND_ERROR     = 2,
    ARA_COM_TIMEOUT        = 3,
    ARA_COM_INVALID_HANDLE = 4,
} ara_com_err_t;

/* ------------------------------------------------------------------ */
/* Skeleton (server-side): OfferService + event publication           */
/* ------------------------------------------------------------------ */

/* Offer a SOME/IP service on the SD multicast group (SWS_CM_00135).
 * Sends one OfferService SD entry immediately and arms the cyclic offer
 * in a background thread (interval_ms = 0 → 3000ms default).
 * Returns ARA_COM_OK or ARA_COM_SEND_ERROR. */
ara_com_err_t ara_com_skeleton_offer(ara_com_instance_t inst,
                                     uint16_t           port,
                                     uint32_t           interval_ms);

/* Stop sending OfferService (SWS_CM_00111). */
void ara_com_skeleton_stop(ara_com_instance_t inst);

/* Fire-and-forget event publish to all known subscribers (SWS_CM_00193).
 * Wraps a SOME/IP notification message on the skeleton's socket.
 * method_id should be an event method ID (bit 15 set, e.g. 0x8001). */
ara_com_err_t ara_com_event_send(ara_com_instance_t inst,
                                 uint16_t           method_id,
                                 const uint8_t     *payload,
                                 size_t             len);

/* ------------------------------------------------------------------ */
/* Proxy (client-side): FindService + Subscribe + Method call         */
/* ------------------------------------------------------------------ */

/* Blocking FindService (SWS_CM_00122).  Listens on the SD multicast group
 * for an OfferService for `inst`.  timeout_ms = 0 → 5000ms default.
 * Returns ARA_COM_OK + fills *out on success, ARA_COM_NOT_FOUND on timeout. */
ara_com_err_t ara_com_proxy_find(ara_com_instance_t  inst,
                                 uint32_t            timeout_ms,
                                 ara_com_handle_t   *out);

/* Subscribe to an EventGroup (SWS_CM_00141).
 * Spawns a receive thread that calls `cb(payload, len, ctx)` on each event.
 * event_group_id: SOME/IP-SD EventGroup ID (usually 0x0001).
 * Returns ARA_COM_OK or ARA_COM_SEND_ERROR. */
ara_com_err_t ara_com_proxy_subscribe(const ara_com_handle_t *h,
                                      uint16_t                event_group_id,
                                      ara_com_event_cb_t      cb,
                                      void                   *ctx);

/* Request/response method call (SWS_CM_00196).
 * Sends a SOME/IP request to the peer and waits for a response (timeout_ms).
 * resp_buf must be at least resp_max bytes; *resp_len is filled on success.
 * Returns ARA_COM_OK, ARA_COM_TIMEOUT or ARA_COM_SEND_ERROR. */
ara_com_err_t ara_com_proxy_call(const ara_com_handle_t *h,
                                 uint16_t                method_id,
                                 const uint8_t          *req,
                                 size_t                  req_len,
                                 uint8_t                *resp_buf,
                                 size_t                  resp_max,
                                 size_t                 *resp_len,
                                 uint32_t                timeout_ms);

#ifdef __cplusplus
}
#endif
#endif /* ARACOM_H */
