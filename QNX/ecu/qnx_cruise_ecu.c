/*
 * qnx_cruise_ecu.c — Cruise-Control ECU demo for QNX SDP 8.0
 *
 * Demonstrates QNX-native automotive patterns:
 *   • QNX IPC channels (ChannelCreate/MsgReceive/MsgReply) for RT signal routing
 *   • DoIP over TCP (port 13400) — UDS diagnostic requests from openSDV host
 *   • SOME/IP over UDP (port 30500) — periodic vehicle signal publication
 *
 * UDS services supported:
 *   0x22 ReadDataByIdentifier  — DID 0x0101 (speed), 0x0102 (CC status/target),
 *                                0x0110 (nav: mode/speed-limit/eta),
 *                                0x0111 (EV: range/ready/regen),
 *                                0x0112 (HVAC: setpoint/fan/AC)
 *   0x2E WriteDataByIdentifier — DID 0x0102/0x0110/0x0111/0x0112 (set target
 *                                values for the demo), requires a prior
 *                                successful 0x27 SecurityAccess unlock
 *   0x31 RoutineControl        — routine 0x0001 (enable/disable CC), requires
 *                                extended session (0x10 0x03)
 *   0x27 SecurityAccess        — level 1 seed/key (key = seed XOR 0xA5A5A5A5;
 *                                a toy algorithm, not a real automotive secret)
 *   0x10 DiagnosticSessionControl — tracks default (0x01) vs extended (0x03)
 *   0x3E TesterPresent         — honors suppressPosRspMsgIndicationBit (0x80)
 *
 * Extended diagnostics (requirements in use_cases/cruise_control/01_requirements/software_requirements.md):
 *   SW-DIAG-001  0x22 on DIDs 0x0200 (lane calib, sint8), 0x0202 (odometer, uint24 km), 0x0203 (trip reset flag);
 *                refused with NRC 0x7F in the default session
 *   SW-DIAG-002  0x2E on DIDs 0x0201 (compass calib) and 0x0204 (lane calib cm), sint8; NRC 0x33 without SecurityAccess
 *   SW-DIAG-003  0x31 routines 0x0101 CompassCalAuto, 0x0102 LaneOffsetCal, 0x0103 TripReset; extended session only
 *   SW-DIAG-004  0x27 level 1, 32-bit seed, key = seed XOR 0xA5A5A5A5, NRC 0x35 on a wrong key
 *   SW-DIAG-005  0x10 Default -> Extended -> Programming; a non-default session ends after 5 s without a request
 *
 * Session/security state is per DoIP TCP connection (reset on accept()),
 * matching ISO 14229/13400 semantics: one diagnostic session per transport
 * connection.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <stdint.h>
#include <pthread.h>
#include <time.h>
#include <signal.h>

#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <sys/select.h>
#include <fcntl.h>

/* QNX native IPC */
#include <sys/neutrino.h>
#include <sys/dispatch.h>
#include <sys/slog2.h>
#include <sched.h>

/* POSIX shared memory — exposes BMS state to other QNX processes/partitions */
#include <sys/mman.h>
#include <fcntl.h>  /* O_RDWR, O_CREAT */

/* AUTOSAR Adaptive ara::com binding — Proxy/Skeleton over SOME/IP-SD */
#include "aracom.h"

/* ------------------------------------------------------------------ */
/* ECU state (shared via IPC channel)                                  */
/* ------------------------------------------------------------------ */
typedef struct {
    uint16_t vehicle_speed_kph;   /* 0–250 km/h */
    uint16_t cc_target_kph;       /* 0–200 km/h */
    uint8_t  cc_enabled;          /* user switch */
    uint8_t  cc_active;           /* system state: 1 when controlling */

    /* VF-064/065/067: turn-by-turn nav upgrade (DID 0x0110) */
    uint8_t  nav_mode;            /* 0=straight 1=left 2=right 3=roundabout 4=uturn 5=merge */
    uint8_t  nav_speed_limit_kph; /* 0–250 */
    uint16_t nav_eta_s;           /* 0–65535 s */

    /* VF-103/104/105: EV / battery status (DID 0x0111) */
    uint16_t ev_range_km;         /* 0–4095 km */
    uint8_t  ev_ready;            /* 0/1 */
    int8_t   ev_regen_kw;         /* -50..+50 */

    /* VF-130/131/132: HVAC / climate (DID 0x0112) */
    uint8_t  hvac_setpoint_c;     /* 16–30 */
    uint8_t  hvac_fan_speed;      /* 0–7 */
    uint8_t  hvac_ac_on;          /* 0/1 */
} ecu_state_t;

/* QNX IPC message layout — use values below _IO_MAX (0x1FF) */
#define IPC_MSG_SET_CC_TARGET  0x0101
#define IPC_MSG_SET_CC_ENABLE  0x0102
#define IPC_MSG_GET_STATE      0x0103

typedef struct {
    struct _pulse hdr;        /* must be first — QNX pulse/msg union */
    uint16_t type;
    uint16_t value;
} ipc_msg_t;

/* ------------------------------------------------------------------ */
/* Globals                                                              */
/* ------------------------------------------------------------------ */
static ecu_state_t g_state = {
    .vehicle_speed_kph = 60,
    .cc_target_kph     = 80,
    .cc_enabled        = 0,
    .cc_active         = 0,

    .nav_mode            = 0,
    .nav_speed_limit_kph = 60,
    .nav_eta_s           = 300,

    .ev_range_km  = 212,
    .ev_ready     = 1,
    .ev_regen_kw  = 0,

    .hvac_setpoint_c = 22,
    .hvac_fan_speed  = 2,
    .hvac_ac_on      = 1,
};
static pthread_mutex_t g_state_mtx = PTHREAD_MUTEX_INITIALIZER;
static int g_ipc_chid = -1;    /* QNX IPC channel id */
static int g_ipc_coid = -1;    /* connection id for self-IPC */
/* name_attach token — allows cross-process name_open("opensdv/cruise_ecu", 0) */
static name_attach_t *s_ipc_na = NULL;

/* slogger2 handle — structured kernel-level logging, readable via slog2info(1) */
static slog2_buffer_t g_slog = NULL;

/* Diagnostic session + SecurityAccess state — one active DoIP connection at
 * a time in this demo, so plain globals (reset per accept()) are sufficient. */
#define UDS_SESSION_DEFAULT   0x01
#define UDS_SESSION_EXTENDED  0x03
#define UDS_SESSION_PROGRAMMING 0x02
#define UDS_S3_TIMEOUT_MS       5000   /* SW-DIAG-005: non-default session ends after 5 s without a request */
static uint8_t  g_session           = UDS_SESSION_DEFAULT;
static uint8_t  g_security_unlocked = 0;
static uint32_t g_sa_seed           = 0;
static int64_t  g_last_request_ms   = 0;

/* Calibration / trip data behind the extended diagnostic DIDs (SW-DIAG-001..003). The "measured" values used
 * by the auto-calibration routines are simulated sensor readings: this ECU has no compass or camera. */
#define SIM_COMPASS_ERR_DEG   (-3)   /* heading error the CompassCalAuto routine "measures" */
#define SIM_LANE_OFFSET_CM    (4)    /* lateral offset the LaneOffsetCal routine "measures" */
#define ODOMETER_START_KM     12345u
static int8_t   g_compass_calib_deg = 0;   /* DID 0x0201 */
static int8_t   g_lane_calib_cm     = 0;   /* DID 0x0200 (read) / 0x0204 (write) */
static uint8_t  g_trip_reset_flag   = 0;   /* DID 0x0203 */
static double   g_odometer_km       = ODOMETER_START_KM;  /* DID 0x0202, integrated from vehicle speed */
static int64_t  g_odo_last_ms       = 0;

static int64_t mono_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

/* ------------------------------------------------------------------ */
/* Service registry — populated by SOME/IP-SD FindService/OfferService */
/* ------------------------------------------------------------------ */
#define SVC_MAX  8
typedef struct {
    uint16_t svc_id;
    uint32_t ip_nbo;    /* network byte order */
    uint16_t port;
    int      valid;
} svc_entry_t;

static svc_entry_t     g_svc_reg[SVC_MAX];
static pthread_mutex_t g_reg_mtx = PTHREAD_MUTEX_INITIALIZER;

static void svc_reg_update(uint16_t svc_id, uint32_t ip_nbo, uint16_t port)
{
    pthread_mutex_lock(&g_reg_mtx);
    for (int i = 0; i < SVC_MAX; i++) {
        if (!g_svc_reg[i].valid || g_svc_reg[i].svc_id == svc_id) {
            g_svc_reg[i].svc_id = svc_id;
            g_svc_reg[i].ip_nbo = ip_nbo;
            g_svc_reg[i].port   = port;
            g_svc_reg[i].valid  = 1;
            break;
        }
    }
    pthread_mutex_unlock(&g_reg_mtx);
}

/* ------------------------------------------------------------------ */
/* BMS state — consumed from Powertrain domain via SOME/IP svc 0x0006 */
/* Exposed via POSIX shared memory (/opensdv_bms_state) so other QNX  */
/* processes/partitions can read it without an IPC message round-trip. */
/* ------------------------------------------------------------------ */
typedef struct {
    uint8_t  soc_pct;      /* 0–100 % */
    uint16_t cell_mv;      /* millivolts */
    int8_t   temp_c;
    uint16_t motor_rpm;
    uint8_t  ready_flags;  /* bit0=HV_Ready, bit1=Inv_Ready, bit2=Coolant_OK */
    int      valid;        /* 0 until first event received */
} bms_state_t;

#define BMS_SHM_NAME  "/opensdv_bms_state"

/* Shared-memory mapped pointer — set in main() before threads start.
 * Falls back to &g_bms_local if shm_open fails (e.g. no /dev/shmem). */
static bms_state_t  g_bms_local = {0};
static bms_state_t *g_bms       = &g_bms_local;  /* points to SHM or local */
static int          g_bms_shm_fd = -1;

static void bms_shm_init(void)
{
    g_bms_shm_fd = shm_open(BMS_SHM_NAME, O_RDWR | O_CREAT, 0666);
    if (g_bms_shm_fd < 0) {
        fprintf(stderr, "[bms_shm] shm_open failed: %s — using local struct\n",
                strerror(errno));
        return;
    }
    if (ftruncate(g_bms_shm_fd, sizeof(bms_state_t)) < 0) {
        fprintf(stderr, "[bms_shm] ftruncate failed: %s — using local struct\n",
                strerror(errno));
        close(g_bms_shm_fd);
        g_bms_shm_fd = -1;
        return;
    }
    void *p = mmap(NULL, sizeof(bms_state_t),
                   PROT_READ | PROT_WRITE, MAP_SHARED, g_bms_shm_fd, 0);
    if (p == MAP_FAILED) {
        fprintf(stderr, "[bms_shm] mmap failed: %s — using local struct\n",
                strerror(errno));
        close(g_bms_shm_fd);
        g_bms_shm_fd = -1;
        return;
    }
    g_bms = (bms_state_t *)p;
    fprintf(stderr, "[bms_shm] mapped %s at %p (%zu bytes)\n",
            BMS_SHM_NAME, p, sizeof(bms_state_t));
}

static pthread_mutex_t g_bms_mtx = PTHREAD_MUTEX_INITIALIZER;

/* ------------------------------------------------------------------ */
/* DoIP constants (ISO 13400-2)                                         */
/* ------------------------------------------------------------------ */
#define DOIP_PORT  13400
#define DOIP_HDR_LEN  8

#define DOIP_VER  0x02
#define DOIP_INV_VER  0xFD

/* Payload types */
#define DOIP_PT_ROUTING_REQ   0x0005
#define DOIP_PT_ROUTING_RESP  0x0006
#define DOIP_PT_DIAG_MSG      0x8001
#define DOIP_PT_DIAG_ACK      0x8002
#define DOIP_PT_DIAG_NACK     0x8003

/* ------------------------------------------------------------------ */
/* SOME/IP constants (simplified — SOME/IP event notification)         */
/* ------------------------------------------------------------------ */
#define SOMEIP_PORT  30500

/* SOME/IP header: service_id(2) + method_id(2) + length(4) +
                   client_id(2) + session_id(2) + proto(1) + iface(1) +
                   msg_type(1) + ret_code(1) = 16 bytes */
#define SOMEIP_HDR_LEN  16

/* Service / method IDs for the CC ECU */
#define CC_SERVICE_ID  0x0CC0
#define CC_METHOD_ID   0x8001  /* event notification */
#define CC_NOTIF_LEN   (SOMEIP_HDR_LEN + 6)  /* +6 bytes payload */

/* ------------------------------------------------------------------ */
/* Helpers                                                              */
/* ------------------------------------------------------------------ */
static uint32_t read_u32_be(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] <<  8) |  (uint32_t)p[3];
}
static void write_u32_be(uint8_t *p, uint32_t v) {
    p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v;
}
static void write_u16_be(uint8_t *p, uint16_t v) {
    p[0] = v >> 8; p[1] = v;
}

/* ------------------------------------------------------------------ */
/* UDS handler — called from DoIP thread                               */
/* ------------------------------------------------------------------ */
static int uds_handle(const uint8_t *req, int req_len,
                      uint8_t *resp, int resp_max)
{
    if (req_len < 1) return 0;
    uint8_t sid = req[0];

    ecu_state_t st;
    pthread_mutex_lock(&g_state_mtx);
    st = g_state;
    pthread_mutex_unlock(&g_state_mtx);

    /* SW-DIAG-005: session timeout. Any request counts as activity; after 5 s of silence a non-default
     * session falls back to default and security access is locked again. */
    int64_t now = mono_ms();
    if (g_session != UDS_SESSION_DEFAULT && now - g_last_request_ms > UDS_S3_TIMEOUT_MS) {
        g_session = UDS_SESSION_DEFAULT;
        g_security_unlocked = 0;
    }
    g_last_request_ms = now;
    /* SW-DIAG-001: odometer (DID 0x0202) integrates the current vehicle speed over elapsed time. */
    if (g_odo_last_ms == 0) g_odo_last_ms = now;
    g_odometer_km += (double)st.vehicle_speed_kph * (double)(now - g_odo_last_ms) / 3600000.0;
    g_odo_last_ms = now;

    /* 0x10 DiagnosticSessionControl (SW-DIAG-005): Default -> Extended, Extended -> Programming */
    if (sid == 0x10) {
        if (req_len < 2) goto nrc_imloif;
        uint8_t new_session = req[1];
        if (new_session == UDS_SESSION_PROGRAMMING && g_session != UDS_SESSION_EXTENDED) {
            resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x22; /* conditionsNotCorrect: only from Extended */
            return 3;
        }
        if (new_session != UDS_SESSION_DEFAULT && new_session != UDS_SESSION_EXTENDED &&
            new_session != UDS_SESSION_PROGRAMMING) {
            resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x12; /* subFunctionNotSupported */
            return 3;
        }
        g_session = new_session;
        if (new_session == UDS_SESSION_DEFAULT) g_security_unlocked = 0;
        resp[0] = 0x50; resp[1] = req[1]; resp[2] = 0x00; resp[3] = 0x19;
        resp[4] = 0x01; resp[5] = 0xF4;
        return 6;
    }

    /* 0x3E TesterPresent */
    if (sid == 0x3E) {
        uint8_t sub = req_len > 1 ? req[1] : 0x00;
        if (sub & 0x80) return 0;  /* suppressPosRspMsgIndicationBit — stay silent */
        resp[0] = 0x7E; resp[1] = sub;
        return 2;
    }

    /* 0x27 SecurityAccess (level 1 only: sub 0x01 requestSeed, 0x02 sendKey) */
    if (sid == 0x27) {
        if (req_len < 2) goto nrc_imloif;
        uint8_t sub = req[1];
        if (sub == 0x01) {
            if (g_session != UDS_SESSION_EXTENDED) {
                resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x22; /* conditionsNotCorrect */
                return 3;
            }
            struct timespec ts;
            clock_gettime(CLOCK_REALTIME, &ts);
            uint32_t seed = (uint32_t)ts.tv_nsec ^ (uint32_t)ts.tv_sec ^
                            (g_sa_seed * 2654435761u + 1u);
            if (seed == 0) seed = 0xA5A5A5A5u;
            g_sa_seed = seed;
            resp[0] = 0x67; resp[1] = 0x01;
            write_u32_be(resp + 2, seed);
            return 6;
        } else if (sub == 0x02) {
            if (req_len < 6) goto nrc_imloif;
            uint32_t key = read_u32_be(req + 2);
            if (g_sa_seed != 0 && key == (g_sa_seed ^ 0xA5A5A5A5u)) {
                g_security_unlocked = 1;
                resp[0] = 0x67; resp[1] = 0x02;
                return 2;
            }
            resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x35; /* invalidKey */
            return 3;
        }
        resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x12; /* subFunctionNotSupported */
        return 3;
    }

    /* 0x22 ReadDataByIdentifier */
    if (sid == 0x22) {
        if (req_len < 3) goto nrc_imloif;
        uint16_t did = ((uint16_t)req[1] << 8) | req[2];
        resp[0] = 0x62; resp[1] = req[1]; resp[2] = req[2];
        if (did == 0x0101) {
            /* vehicle speed — 2 bytes, unit: km/h */
            resp[3] = st.vehicle_speed_kph >> 8;
            resp[4] = st.vehicle_speed_kph & 0xFF;
            return 5;
        } else if (did == 0x0102) {
            /* CC status (1) + target speed (2) */
            resp[3] = (st.cc_enabled << 1) | st.cc_active;
            resp[4] = st.cc_target_kph >> 8;
            resp[5] = st.cc_target_kph & 0xFF;
            return 6;
        } else if (did == 0x0110) {
            /* nav mode (1) + speed limit (1) + eta seconds (2) */
            resp[3] = st.nav_mode;
            resp[4] = st.nav_speed_limit_kph;
            resp[5] = st.nav_eta_s >> 8;
            resp[6] = st.nav_eta_s & 0xFF;
            return 7;
        } else if (did == 0x0111) {
            /* ev range (2) + ready (1) + regen kw signed (1) */
            resp[3] = st.ev_range_km >> 8;
            resp[4] = st.ev_range_km & 0xFF;
            resp[5] = st.ev_ready;
            resp[6] = (uint8_t)st.ev_regen_kw;
            return 7;
        } else if (did == 0x0112) {
            /* hvac setpoint (1) + fan speed (1) + ac on (1) */
            resp[3] = st.hvac_setpoint_c;
            resp[4] = st.hvac_fan_speed;
            resp[5] = st.hvac_ac_on;
            return 6;
        } else if (did == 0x0200 || did == 0x0201 || did == 0x0202 || did == 0x0203 || did == 0x0204) {
            /* SW-DIAG-001: calibration / trip data, readable only outside the default session */
            if (g_session == UDS_SESSION_DEFAULT) {
                resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x7F; /* serviceNotSupportedInActiveSession */
                return 3;
            }
            if (did == 0x0200 || did == 0x0204) { resp[3] = (uint8_t)g_lane_calib_cm;     return 4; }
            if (did == 0x0201)                  { resp[3] = (uint8_t)g_compass_calib_deg; return 4; }
            if (did == 0x0203)                  { resp[3] = g_trip_reset_flag;            return 4; }
            uint32_t odo = (uint32_t)g_odometer_km;        /* 0x0202: uint24, km */
            resp[3] = (odo >> 16) & 0xFF; resp[4] = (odo >> 8) & 0xFF; resp[5] = odo & 0xFF;
            return 6;
        } else if (did == 0x0113) {
            /* Powertrain/BMS state consumed via SOME/IP svc 0x0006.
             * g_bms points to SHM /opensdv_bms_state — other QNX processes
             * can read it directly via shm_open + mmap without IPC messages. */
            bms_state_t bms;
            pthread_mutex_lock(&g_bms_mtx);
            bms = *g_bms;
            pthread_mutex_unlock(&g_bms_mtx);
            if (!bms.valid) {
                resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x31; /* requestOutOfRange */
                return 3;
            }
            /* soc_pct(1) + cell_mv(2 BE) + temp_c(1) + motor_rpm(2 BE) + ready_flags(1) */
            resp[3] = bms.soc_pct;
            resp[4] = bms.cell_mv >> 8; resp[5] = bms.cell_mv & 0xFF;
            resp[6] = (uint8_t)bms.temp_c;
            resp[7] = bms.motor_rpm >> 8; resp[8] = bms.motor_rpm & 0xFF;
            resp[9] = bms.ready_flags;
            return 10;
        } else {
            /* 0x31 requestOutOfRange */
            resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x31;
            return 3;
        }
    }

    /* 0x2E WriteDataByIdentifier */
    if (sid == 0x2E) {
        if (req_len < 4) goto nrc_imloif;
        if (!g_security_unlocked) {
            resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x33; /* securityAccessDenied */
            return 3;
        }
        uint16_t did = ((uint16_t)req[1] << 8) | req[2];
        if (did == 0x0201 || did == 0x0204) {
            /* SW-DIAG-002: sint8 calibration offsets, only after SecurityAccess */
            if (did == 0x0201) g_compass_calib_deg = (int8_t)req[3];
            else               g_lane_calib_cm     = (int8_t)req[3];
            resp[0] = 0x6E; resp[1] = req[1]; resp[2] = req[2];
            return 3;
        }
        if (did == 0x0102) {
            if (req_len < 5) goto nrc_imloif;
            uint16_t new_target = ((uint16_t)req[3] << 8) | req[4];
            if (new_target > 200) {
                resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x31;
                return 3;
            }
            pthread_mutex_lock(&g_state_mtx);
            g_state.cc_target_kph = new_target;
            pthread_mutex_unlock(&g_state_mtx);
            resp[0] = 0x6E; resp[1] = req[1]; resp[2] = req[2];
            return 3;
        } else if (did == 0x0110) {
            if (req_len < 7) goto nrc_imloif;
            pthread_mutex_lock(&g_state_mtx);
            g_state.nav_mode            = req[3];
            g_state.nav_speed_limit_kph = req[4];
            g_state.nav_eta_s           = ((uint16_t)req[5] << 8) | req[6];
            pthread_mutex_unlock(&g_state_mtx);
            resp[0] = 0x6E; resp[1] = req[1]; resp[2] = req[2];
            return 3;
        } else if (did == 0x0111) {
            if (req_len < 7) goto nrc_imloif;
            pthread_mutex_lock(&g_state_mtx);
            g_state.ev_range_km = ((uint16_t)req[3] << 8) | req[4];
            g_state.ev_ready    = req[5];
            g_state.ev_regen_kw = (int8_t)req[6];
            pthread_mutex_unlock(&g_state_mtx);
            resp[0] = 0x6E; resp[1] = req[1]; resp[2] = req[2];
            return 3;
        } else if (did == 0x0112) {
            if (req_len < 6) goto nrc_imloif;
            pthread_mutex_lock(&g_state_mtx);
            g_state.hvac_setpoint_c = req[3];
            g_state.hvac_fan_speed  = req[4];
            g_state.hvac_ac_on      = req[5];
            pthread_mutex_unlock(&g_state_mtx);
            resp[0] = 0x6E; resp[1] = req[1]; resp[2] = req[2];
            return 3;
        } else {
            resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x31;
            return 3;
        }
    }

    /* 0x31 RoutineControl */
    if (sid == 0x31) {
        if (req_len < 4) goto nrc_imloif;
        uint8_t sub = req[1];  /* 0x01=start, 0x02=stop, 0x03=result */
        uint16_t rid = ((uint16_t)req[2] << 8) | req[3];
        if (rid == 0x0001) {
            if (g_session != UDS_SESSION_EXTENDED) {
                resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x22; /* conditionsNotCorrect */
                return 3;
            }
            pthread_mutex_lock(&g_state_mtx);
            if (sub == 0x01) {
                g_state.cc_enabled = 1;
                /* activate if speed >= 30 km/h */
                g_state.cc_active = (g_state.vehicle_speed_kph >= 30) ? 1 : 0;
            } else if (sub == 0x02) {
                g_state.cc_enabled = 0;
                g_state.cc_active  = 0;
            }
            pthread_mutex_unlock(&g_state_mtx);
            resp[0] = 0x71; resp[1] = sub; resp[2] = req[2]; resp[3] = req[3];
            resp[4] = g_state.cc_active;
            return 5;
        } else if (rid == 0x0101 || rid == 0x0102 || rid == 0x0103) {
            /* SW-DIAG-003: calibration / trip routines, extended session only */
            if (g_session != UDS_SESSION_EXTENDED) {
                resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x22; /* conditionsNotCorrect */
                return 3;
            }
            if (sub != 0x01) {
                resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x12; /* only startRoutine is supported */
                return 3;
            }
            if (rid == 0x0101)      g_compass_calib_deg = SIM_COMPASS_ERR_DEG;   /* CompassCalAuto */
            else if (rid == 0x0102) g_lane_calib_cm     = SIM_LANE_OFFSET_CM;    /* LaneOffsetCal */
            else                    g_trip_reset_flag   = 1;                     /* TripReset */
            resp[0] = 0x71; resp[1] = sub; resp[2] = req[2]; resp[3] = req[3];
            resp[4] = 0x00;                                                      /* routine status: ok */
            return 5;
        } else {
            resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x31;
            return 3;
        }
    }

    /* service not supported */
    resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x11;
    return 3;

nrc_imloif:
    resp[0] = 0x7F; resp[1] = sid; resp[2] = 0x13;
    return 3;
}

/* ------------------------------------------------------------------ */
/* DoIP thread                                                          */
/* ------------------------------------------------------------------ */
static void *doip_thread(void *arg)
{
    (void)arg;
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) { perror("DoIP socket"); return NULL; }

    int yes = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_port   = htons(DOIP_PORT),
        .sin_addr   = { .s_addr = INADDR_ANY },
    };
    if (bind(srv, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("DoIP bind"); close(srv); return NULL;
    }
    listen(srv, 5);
    slog2f(g_slog, 0, SLOG2_INFO, "[DoIP] Listening on TCP :%d", DOIP_PORT);

    uint8_t buf[1024];
    uint8_t uds_req[256], uds_resp[256];
    uint8_t doip_resp[512];

    while (1) {
        struct sockaddr_in ca;
        socklen_t cal = sizeof(ca);
        int cli = accept(srv, (struct sockaddr *)&ca, &cal);
        if (cli < 0) continue;

        slog2f(g_slog, 0, SLOG2_INFO, "[DoIP] Connection from %s", inet_ntoa(ca.sin_addr));

        /* New connection — fresh diagnostic session, SA unlocked, per 14229/13400 */
        g_session = UDS_SESSION_DEFAULT;
        g_security_unlocked = 0;
        g_sa_seed = 0;

        /* Handle one connection (sequential — sufficient for demo) */
        int active = 1;
        while (active) {
            /* Read DoIP header (8 bytes) */
            int n = recv(cli, buf, DOIP_HDR_LEN, MSG_WAITALL);
            if (n != DOIP_HDR_LEN) { active = 0; break; }

            /* uint8_t ver = buf[0]; */
            uint16_t ptype  = ((uint16_t)buf[2] << 8) | buf[3];
            uint32_t plen   = read_u32_be(buf + 4);
            if (plen > sizeof(buf) - DOIP_HDR_LEN) { active = 0; break; }

            /* Read payload */
            if (plen > 0) {
                n = recv(cli, buf + DOIP_HDR_LEN, plen, MSG_WAITALL);
                if ((uint32_t)n != plen) { active = 0; break; }
            }
            uint8_t *payload = buf + DOIP_HDR_LEN;

            if (ptype == DOIP_PT_ROUTING_REQ) {
                /* Routing activation — accept unconditionally */
                doip_resp[0] = DOIP_VER;
                doip_resp[1] = DOIP_INV_VER;
                write_u16_be(doip_resp + 2, DOIP_PT_ROUTING_RESP);
                write_u32_be(doip_resp + 4, 9);
                /* logical addr (2) + src addr (2) + ack code (1) + reserved (4) */
                doip_resp[8]  = 0x0E; doip_resp[9]  = 0x80;  /* tester addr */
                doip_resp[10] = 0x00; doip_resp[11] = 0x01;  /* ecu addr */
                doip_resp[12] = 0x10;                         /* success */
                doip_resp[13] = 0; doip_resp[14] = 0; doip_resp[15] = 0; doip_resp[16] = 0;
                send(cli, doip_resp, 17, 0);

            } else if (ptype == DOIP_PT_DIAG_MSG) {
                /* Diagnostic message: src(2) + tgt(2) + UDS payload */
                if (plen < 5) { active = 0; break; }
                uint8_t *uds = payload + 4;
                int uds_len  = plen - 4;

                /* UDS ACK first */
                doip_resp[0] = DOIP_VER;
                doip_resp[1] = DOIP_INV_VER;
                write_u16_be(doip_resp + 2, DOIP_PT_DIAG_ACK);
                write_u32_be(doip_resp + 4, 5);
                doip_resp[8] = payload[2]; doip_resp[9] = payload[3]; /* echo src */
                doip_resp[10] = payload[0]; doip_resp[11] = payload[1];
                doip_resp[12] = 0x00;  /* ack code */
                send(cli, doip_resp, 13, 0);

                /* Process UDS and reply */
                memcpy(uds_req, uds, uds_len);
                int resp_len = uds_handle(uds_req, uds_len,
                                          uds_resp, sizeof(uds_resp));
                if (resp_len > 0) {
                    doip_resp[0] = DOIP_VER;
                    doip_resp[1] = DOIP_INV_VER;
                    write_u16_be(doip_resp + 2, DOIP_PT_DIAG_MSG);
                    write_u32_be(doip_resp + 4, 4 + resp_len);
                    doip_resp[8] = 0x00; doip_resp[9] = 0x01; /* ecu src */
                    doip_resp[10] = payload[0]; doip_resp[11] = payload[1]; /* tester dst */
                    memcpy(doip_resp + 12, uds_resp, resp_len);
                    send(cli, doip_resp, 12 + resp_len, 0);
                }
            }
            /* Ignore other message types */
        }
        close(cli);
    }
    close(srv);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP publisher thread                                             */
/* ------------------------------------------------------------------ */
static void *someip_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("SOME/IP socket"); return NULL; }

    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));

    struct sockaddr_in dst = {
        .sin_family = AF_INET,
        .sin_port   = htons(SOMEIP_PORT),
        .sin_addr   = { .s_addr = inet_addr("10.0.2.2") },  /* QEMU host */
    };

    slog2f(g_slog, 0, SLOG2_INFO,
           "[SOME/IP] Publishing to 10.0.2.2:%d (100ms, SIGEV_PULSE timer)", SOMEIP_PORT);

    /* Use POSIX-RT timer_create with SIGEV_PULSE — the idiomatic QNX RT pattern.
     * A dedicated channel receives only the timer pulse; MsgReceivePulse blocks
     * the thread until the kernel delivers the 100ms tick with zero drift.
     * SIGEV_PULSE is preferred over SIGEV_SIGNAL on QNX because pulses are
     * queued in the channel (no signal mask needed) and integrate naturally
     * with the Neutrino message-passing model. */
    int timer_chid = ChannelCreate(0);
    if (timer_chid == -1) { perror("[SOME/IP] ChannelCreate"); close(sock); return NULL; }
    int timer_coid = ConnectAttach(0, 0, timer_chid, _NTO_SIDE_CHANNEL, 0);
    if (timer_coid == -1) {
        perror("[SOME/IP] ConnectAttach");
        ChannelDestroy(timer_chid);
        close(sock);
        return NULL;
    }

    struct sigevent sev;
    memset(&sev, 0, sizeof(sev));
    sev.sigev_notify   = SIGEV_PULSE;
    sev.sigev_coid     = timer_coid;
    sev.sigev_code     = _PULSE_CODE_MINAVAIL;
    sev.sigev_priority = SIGEV_PULSE_PRIO_INHERIT;

    timer_t tid;
    if (timer_create(CLOCK_MONOTONIC, &sev, &tid) == -1) {
        perror("[SOME/IP] timer_create");
        ConnectDetach(timer_coid);
        ChannelDestroy(timer_chid);
        close(sock);
        return NULL;
    }

    struct itimerspec its = {
        .it_interval = { .tv_sec = 0, .tv_nsec = 100000000L }, /* 100 ms */
        .it_value    = { .tv_sec = 0, .tv_nsec = 100000000L }, /* first fire */
    };
    timer_settime(tid, 0, &its, NULL);

    uint8_t pkt[CC_NOTIF_LEN];
    uint16_t session = 0;
    struct _pulse pulse;

    while (1) {
        /* Block until the 100 ms pulse fires — QNX-native RT tick */
        MsgReceivePulse(timer_chid, &pulse, sizeof(pulse), NULL);

        session++;

        pthread_mutex_lock(&g_state_mtx);
        ecu_state_t st = g_state;

        /* Simulate speed ramp when CC is active */
        if (st.cc_active) {
            if (st.vehicle_speed_kph < st.cc_target_kph)
                g_state.vehicle_speed_kph++;
            else if (st.vehicle_speed_kph > st.cc_target_kph)
                g_state.vehicle_speed_kph--;
        }
        pthread_mutex_unlock(&g_state_mtx);

        /* Build SOME/IP notification packet */
        write_u16_be(pkt + 0, CC_SERVICE_ID);
        write_u16_be(pkt + 2, CC_METHOD_ID);
        write_u32_be(pkt + 4, 8 + 6);   /* length = header_tail(8) + payload(6) */
        write_u16_be(pkt + 8,  0x0000);  /* client id */
        write_u16_be(pkt + 10, session);
        pkt[12] = 0x01;  /* protocol version */
        pkt[13] = 0x01;  /* interface version */
        pkt[14] = 0x02;  /* message type: notification */
        pkt[15] = 0x00;  /* return code: OK */
        /* Payload: speed(2) + cc_flags(1) + target(2) + padding(1) */
        write_u16_be(pkt + 16, st.vehicle_speed_kph);
        pkt[18] = (st.cc_enabled << 1) | st.cc_active;
        write_u16_be(pkt + 19, st.cc_target_kph);
        pkt[21] = 0x00;

        sendto(sock, pkt, CC_NOTIF_LEN, 0,
               (struct sockaddr *)&dst, sizeof(dst));

        /* Also publish vehicle state to Cockpit domain IC cluster */
        struct sockaddr_in cockpit_dst = {
            .sin_family = AF_INET,
            .sin_port   = htons(30500),
            .sin_addr   = { .s_addr = inet_addr("192.168.10.2") },
        };
        sendto(sock, pkt, CC_NOTIF_LEN, 0,
               (struct sockaddr *)&cockpit_dst, sizeof(cockpit_dst));
    }
    timer_delete(tid);
    ConnectDetach(timer_coid);
    ChannelDestroy(timer_chid);
    close(sock);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* QNX IPC server thread — demonstrates native QNX messaging           */
/* ------------------------------------------------------------------ */
static void *ipc_thread(void *arg)
{
    (void)arg;

    /* name_attach() registers a QNX pathname so any process on the node can
     * discover and connect to this channel with:
     *   int coid = name_open("opensdv/cruise_ecu", 0);
     * It internally calls ChannelCreate and returns its chid in na->chid.
     * Falls back to anonymous ChannelCreate if the namespace is unavailable
     * (e.g. procnto not yet fully up during early IFS startup). */
    s_ipc_na = name_attach(NULL, "opensdv/cruise_ecu", 0);
    if (s_ipc_na == NULL) {
        perror("[IPC] name_attach(opensdv/cruise_ecu) — falling back to ChannelCreate");
        g_ipc_chid = ChannelCreate(0);
        if (g_ipc_chid == -1) { perror("ChannelCreate"); return NULL; }
    } else {
        g_ipc_chid = s_ipc_na->chid;
        slog2f(g_slog, 0, SLOG2_INFO,
               "[IPC] registered pathname \"opensdv/cruise_ecu\" (chid=%d); "
               "cross-process: coid = name_open(\"opensdv/cruise_ecu\", 0)", g_ipc_chid);
    }

    /* Self-connection — used by DoIP thread to call MsgSend() without
     * knowing the channel ID directly (decoupled from the DoIP handler). */
    g_ipc_coid = ConnectAttach(0, 0, g_ipc_chid, _NTO_SIDE_CHANNEL, 0);
    if (g_ipc_coid == -1) {
        perror("ConnectAttach");
        return NULL;
    }

    slog2f(g_slog, 0, SLOG2_INFO, "[IPC] QNX channel %d ready (MsgReceive loop)", g_ipc_chid);

    ipc_msg_t msg;
    struct _msg_info info;

    while (1) {
        int rcvid = MsgReceive(g_ipc_chid, &msg, sizeof(msg), &info);
        if (rcvid == -1) {
            if (errno == EINTR) continue;
            perror("MsgReceive");
            break;
        }

        if (rcvid == 0) {
            /* Pulse — ignore */
            continue;
        }

        /* Handle typed messages */
        pthread_mutex_lock(&g_state_mtx);
        switch (msg.type) {
            case IPC_MSG_SET_CC_TARGET:
                if (msg.value <= 200) g_state.cc_target_kph = msg.value;
                break;
            case IPC_MSG_SET_CC_ENABLE:
                g_state.cc_enabled = msg.value ? 1 : 0;
                g_state.cc_active  = g_state.cc_enabled &&
                                     (g_state.vehicle_speed_kph >= 30) ? 1 : 0;
                break;
            case IPC_MSG_GET_STATE:
                /* read-only query — no mutation, reply carries full state */
                break;
            default:
                break;
        }
        ecu_state_t reply_st = g_state;
        pthread_mutex_unlock(&g_state_mtx);

        MsgReply(rcvid, EOK, &reply_st, sizeof(reply_st));
    }

    /* Clean up the named pathname so a restarted ECU can re-register it. */
    if (s_ipc_na != NULL) {
        name_detach(s_ipc_na, 0);
        s_ipc_na = NULL;
    }
    return NULL;
}

/* ------------------------------------------------------------------ */
/* SOME/IP-SD OfferService (AUTOSAR PRS_SOMEIPSD 4.4)                  */
/* ------------------------------------------------------------------ */
#define SOMEIP_SD_PORT  30490

static uint32_t sd_local_ip(void)
{
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    if (s < 0) return 0;
    struct sockaddr_in d = { .sin_family = AF_INET,
        .sin_addr.s_addr = inet_addr("255.255.255.255"), .sin_port = htons(SOMEIP_SD_PORT) };
    connect(s, (struct sockaddr *)&d, sizeof(d));
    struct sockaddr_in src; socklen_t l = sizeof(src);
    getsockname(s, (struct sockaddr *)&src, &l);
    close(s);
    return src.sin_addr.s_addr;
}

static void sd_build_offer(uint8_t *pkt, uint16_t svc_id, uint32_t nbo_ip,
                            uint16_t port, uint16_t session)
{
    memset(pkt, 0, 56);
    /* SOME/IP header */
    pkt[0]=0xFF; pkt[1]=0xFF; pkt[2]=0x81; pkt[3]=0x00;
    pkt[4]=0; pkt[5]=0; pkt[6]=0; pkt[7]=48;
    pkt[8]=0; pkt[9]=0;
    pkt[10]=session>>8; pkt[11]=session&0xFF;
    pkt[12]=0x01; pkt[13]=0x01; pkt[14]=0x02; pkt[15]=0x00;
    /* SD flags+reserved */
    pkt[16]=0x00; pkt[17]=0; pkt[18]=0; pkt[19]=0;
    /* entries array length = 16 */
    pkt[20]=0; pkt[21]=0; pkt[22]=0; pkt[23]=16;
    /* OfferService entry */
    pkt[24]=0x01; pkt[25]=0x00; pkt[26]=0x00; pkt[27]=0x11;
    pkt[28]=svc_id>>8; pkt[29]=svc_id&0xFF;
    pkt[30]=0x00; pkt[31]=0x01;
    pkt[32]=0x01; pkt[33]=0x00; pkt[34]=0x00; pkt[35]=0x05;
    pkt[36]=0; pkt[37]=0; pkt[38]=0; pkt[39]=1;
    /* options array length = 12 */
    pkt[40]=0; pkt[41]=0; pkt[42]=0; pkt[43]=12;
    /* IPv4 Endpoint option */
    pkt[44]=0; pkt[45]=9; pkt[46]=0x04; pkt[47]=0x00;
    memcpy(pkt+48, &nbo_ip, 4);
    pkt[52]=0x00; pkt[53]=0x11;
    pkt[54]=port>>8; pkt[55]=port&0xFF;
}

/* Build FindService SD packet (44 bytes, no endpoint option) */
static void sd_build_find(uint8_t *pkt, uint16_t svc_id, uint16_t session)
{
    memset(pkt, 0, 44);
    /* SOME/IP-SD header */
    pkt[0]=0xFF; pkt[1]=0xFF; pkt[2]=0x81; pkt[3]=0x00;
    pkt[4]=0; pkt[5]=0; pkt[6]=0; pkt[7]=36;   /* length=36 */
    pkt[8]=0; pkt[9]=0;
    pkt[10]=session>>8; pkt[11]=session&0xFF;
    pkt[12]=0x01; pkt[13]=0x01; pkt[14]=0x01; pkt[15]=0x00;
    /* SD flags */
    pkt[16]=0x00; pkt[17]=0; pkt[18]=0; pkt[19]=0;
    /* entries array length = 16 */
    pkt[20]=0; pkt[21]=0; pkt[22]=0; pkt[23]=16;
    /* FindService entry: type=0x00 */
    pkt[24]=0x00; pkt[25]=0x00; pkt[26]=0x00; pkt[27]=0x11;
    pkt[28]=svc_id>>8; pkt[29]=svc_id&0xFF;
    pkt[30]=0xFF; pkt[31]=0xFF;  /* instance = any */
    pkt[32]=0xFF; pkt[33]=0x00; pkt[34]=0x00; pkt[35]=0x03;
    pkt[36]=0; pkt[37]=0; pkt[38]=0; pkt[39]=1;
    /* options array length = 0 */
    pkt[40]=0; pkt[41]=0; pkt[42]=0; pkt[43]=0;
}

/* Parse OfferService from SD buffer — extract svc_id, IP, port */
static int sd_parse_offer(const uint8_t *pkt, int len,
                           uint16_t *svc_out, uint32_t *ip_out, uint16_t *port_out)
{
    if (len < 56) return 0;
    /* Check SOME/IP-SD magic: svc=0xFFFF method=0x8100 */
    if (pkt[0] != 0xFF || pkt[1] != 0xFF) return 0;
    /* msg_type must be 0x02 (notification) for SD */
    if (pkt[14] != 0x02) return 0;
    /* Entry type 0x01 = OfferService */
    if (pkt[24] != 0x01) return 0;
    *svc_out  = ((uint16_t)pkt[28] << 8) | pkt[29];
    /* IPv4 endpoint option starts at pkt[48] */
    *ip_out   = (uint32_t)pkt[48] | ((uint32_t)pkt[49]<<8) |
                ((uint32_t)pkt[50]<<16) | ((uint32_t)pkt[51]<<24); /* NBO already */
    *port_out = ((uint16_t)pkt[54] << 8) | pkt[55];
    return 1;
}

/*
 * Combined SD thread:
 *   • Binds to :30490 (SO_REUSEADDR) to receive OfferService from peers
 *   • Every 3s: sends OfferService for svc 0x0001 (ADAS) — existing behaviour
 *   • Every 10s: sends FindService for svc 0x0006 (Powertrain) + 0x0004 (Body)
 *   • Processes incoming SD: on OfferService → updates g_svc_reg
 *
 * This demonstrates SOME/IP-SD dynamic service discovery: ADAS does not
 * hardcode the Powertrain IP — it learns it at runtime from SD.
 */
static void *sd_find_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("[SD] socket"); return NULL; }

    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST,  &yes, sizeof(yes));
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR,  &yes, sizeof(yes));

    struct sockaddr_in bind_addr = {
        .sin_family      = AF_INET,
        .sin_port        = htons(SOMEIP_SD_PORT),
        .sin_addr.s_addr = INADDR_ANY,
    };
    if (bind(sock, (struct sockaddr*)&bind_addr, sizeof(bind_addr)) < 0) {
        perror("[SD] bind :30490");
        /* non-fatal — still broadcast offers */
    }

    struct sockaddr_in bcast = {
        .sin_family      = AF_INET,
        .sin_port        = htons(SOMEIP_SD_PORT),
        .sin_addr.s_addr = inet_addr("255.255.255.255"),
    };

    uint32_t my_ip = sd_local_ip();
    uint16_t session = 0;
    uint8_t  pkt[56];
    int      tick = 0;  /* counts 1s sleeps */

    printf("[SD] SOME/IP-SD: OfferService svc=0x0001 (ADAS) + FindService svc=0x0006/0x0004\n");

    /* ara::com Skeleton — OfferService via the AUTOSAR AP SWS_CM_00135 binding.
     * This runs in parallel with the raw SD thread above: same SOME/IP-SD wire
     * format, ara::com-spec API surface.  Interval 3000ms matches AUTOSAR default. */
    {
        ara_com_instance_t adas_inst = { .service_id = 0x0001, .instance_id = 0x0001 };
        ara_com_skeleton_offer(adas_inst, SOMEIP_PORT, 3000);
    }

    /* Non-blocking receive timeout = 1s so we can send periodically */
    struct timeval tv = { .tv_sec = 1, .tv_usec = 0 };
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    while (1) {
        /* ── Periodic transmit ── */
        if ((tick % 3) == 0) {
            /* OfferService: svc 0x0001 (ADAS) */
            sd_build_offer(pkt, 0x0001, my_ip, SOMEIP_PORT, ++session);
            sendto(sock, pkt, 56, 0, (struct sockaddr*)&bcast, sizeof(bcast));
        }
        if ((tick % 10) == 1) {
            /* FindService: Powertrain svc 0x0006 */
            sd_build_find(pkt, 0x0006, ++session);
            sendto(sock, pkt, 44, 0, (struct sockaddr*)&bcast, sizeof(bcast));
            /* FindService: Body svc 0x0004 */
            sd_build_find(pkt, 0x0004, ++session);
            sendto(sock, pkt, 44, 0, (struct sockaddr*)&bcast, sizeof(bcast));
        }

        /* ── Receive loop (up to 1s window) ── */
        uint8_t rbuf[256];
        struct sockaddr_in from;
        socklen_t fromlen = sizeof(from);
        ssize_t n = recvfrom(sock, rbuf, sizeof(rbuf), 0,
                             (struct sockaddr*)&from, &fromlen);
        if (n > 0) {
            uint16_t svc; uint32_t ip_nbo; uint16_t port;
            if (sd_parse_offer(rbuf, (int)n, &svc, &ip_nbo, &port)) {
                /* Skip own offers (don't register ourselves) */
                if (svc != 0x0001) {
                    struct in_addr a; a.s_addr = ip_nbo;
                    printf("[SD] OfferService svc=0x%04X from %s:%u — registered\n",
                           svc, inet_ntoa(a), port);
                    svc_reg_update(svc, ip_nbo, port);
                }
            }
        }

        sleep(1);
        tick++;
    }
    close(sock);
    return NULL;
}

/*
 * SOME/IP consumer thread — subscribes to Powertrain domain (svc 0x0006).
 *
 * Binds to :30505 (SO_REUSEADDR) so it receives Powertrain broadcast events.
 * Decodes three event methods:
 *   0x8001 — BMS state: soc_pct(1) + cell_mv(2 BE) + temp_c(1)
 *   0x8002 — Motor state: rpm(2 BE) + torque(2 BE) + regen_pct(1)
 *   0x8003 — Drivetrain: gear_pos(1) + ready_flags(1)
 *
 * Stored results are readable via UDS DID 0x0113 and included in
 * the ADAS SOME/IP notification — completing the SOA consumer loop.
 */
static void *someip_consumer_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) { perror("[CONSUMER] socket"); return NULL; }

    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    struct sockaddr_in bind_addr = {
        .sin_family      = AF_INET,
        .sin_port        = htons(30505),   /* Powertrain SOME/IP port */
        .sin_addr.s_addr = INADDR_ANY,
    };
    if (bind(sock, (struct sockaddr*)&bind_addr, sizeof(bind_addr)) < 0) {
        perror("[CONSUMER] bind :30505");
        close(sock);
        return NULL;
    }

    printf("[CONSUMER] Subscribed to Powertrain svc=0x0006 on :30505 (BMS+Motor events)\n");

    uint8_t buf[256];
    while (1) {
        ssize_t n = recv(sock, buf, sizeof(buf), 0);
        if (n < SOMEIP_HDR_LEN) continue;

        uint16_t svc_id    = ((uint16_t)buf[0] << 8) | buf[1];
        uint16_t method_id = ((uint16_t)buf[2] << 8) | buf[3];
        uint32_t len_field = read_u32_be(buf + 4);
        int payload_len    = (int)(len_field > 8 ? len_field - 8 : 0);

        if (svc_id != 0x0006) continue;
        if (n < SOMEIP_HDR_LEN + payload_len) continue;
        uint8_t *pl = buf + SOMEIP_HDR_LEN;

        if (method_id == 0x8001 && payload_len >= 4) {
            /* BMS state: soc(1) + cell_mv(2 BE) + temp(1) */
            pthread_mutex_lock(&g_bms_mtx);
            g_bms->soc_pct  = pl[0];
            g_bms->cell_mv  = ((uint16_t)pl[1] << 8) | pl[2];
            g_bms->temp_c   = (int8_t)pl[3];
            g_bms->valid    = 1;
            pthread_mutex_unlock(&g_bms_mtx);
            slog2f(g_slog, 0, SLOG2_INFO,
                   "[CONSUMER] BMS: SoC=%d%% cell=%dmV temp=%d°C",
                   pl[0], ((int)pl[1]<<8)|pl[2], (int8_t)pl[3]);
        }
        if (method_id == 0x8002 && payload_len >= 5) {
            /* Motor: rpm(2 BE) + torque(2 BE) + regen(1) */
            pthread_mutex_lock(&g_bms_mtx);
            g_bms->motor_rpm = ((uint16_t)pl[0] << 8) | pl[1];
            pthread_mutex_unlock(&g_bms_mtx);
        }
        if (method_id == 0x8003 && payload_len >= 2) {
            /* Drivetrain: gear(1) + ready_flags(1) */
            pthread_mutex_lock(&g_bms_mtx);
            g_bms->ready_flags = pl[1];
            pthread_mutex_unlock(&g_bms_mtx);
        }
    }
    close(sock);
    return NULL;
}

/* ------------------------------------------------------------------ */
/* main                                                                 */
/* ------------------------------------------------------------------ */
int main(void)
{
    /* ── slogger2 init — structured kernel logging, readable via slog2info(1) ── */
    {
        slog2_buffer_set_config_t scfg = {
            .buffer_set_name   = "opensdv_ecu",
            .num_buffers       = 1,
            .verbosity_level   = SLOG2_INFO,
            .buffer_config[0]  = { .buffer_name = "ecu", .num_pages = 2 },
        };
        if (slog2_register(&scfg, &g_slog, 0) != 0) {
            fprintf(stderr, "[ECU] slogger2 not available — stdout fallback\n");
        }
    }

    printf("\n");
    printf("===================================================\n");
    printf("  QNX Cruise-Control ECU  (openSDV hackathon demo) \n");
    printf("  QNX SDP 8.0 (x86_64) — SDV SOA consumer+producer\n");
    printf("===================================================\n");
    printf("  DoIP TCP    : port %d\n", DOIP_PORT);
    printf("  SOME/IP UDP : port %d (-> 10.0.2.2)\n", SOMEIP_PORT);
    printf("  SOME/IP-SD  : port %d (OfferService + FindService)\n", SOMEIP_SD_PORT);
    printf("  SOME/IP rx  : port 30505 (Powertrain BMS/Motor consumer)\n");
    printf("  QNX IPC     : name_attach/name_open + MsgReceive\n");
    printf("  SHM IPC     : shm_open/mmap %s (BMS cross-process)\n", BMS_SHM_NAME);
    printf("  Logging     : slogger2 (opensdv_ecu/ecu) — slog2info -b opensdv_ecu\n");
    printf("  UDS DID 0x0113: BMS state (consumed from Powertrain via SOME/IP)\n");
    printf("===================================================\n\n");

    /* Open/create POSIX shared memory for BMS state — allows other QNX processes
     * to read g_bms directly via shm_open(BMS_SHM_NAME) + mmap, without IPC. */
    bms_shm_init();

    pthread_t t_doip, t_someip, t_ipc, t_sd, t_consumer;

    pthread_create(&t_ipc,      NULL, ipc_thread,              NULL);
    pthread_create(&t_doip,     NULL, doip_thread,             NULL);
    pthread_create(&t_sd,       NULL, sd_find_thread,          NULL);
    pthread_create(&t_consumer, NULL, someip_consumer_thread,  NULL);

    /* someip_thread runs SCHED_RR at priority 10 — deterministic 100ms cadence */
    {
        pthread_attr_t attr;
        struct sched_param sp = { .sched_priority = 10 };
        pthread_attr_init(&attr);
        pthread_attr_setschedpolicy(&attr, SCHED_RR);
        pthread_attr_setschedparam(&attr, &sp);
        pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
        pthread_create(&t_someip, &attr, someip_thread, NULL);
        pthread_attr_destroy(&attr);
    }

    /* Wait 500ms for channel to be created, then send a self-IPC demo */
    struct timespec ts = { .tv_sec = 0, .tv_nsec = 500000000L };
    nanosleep(&ts, NULL);

    if (g_ipc_coid != -1) {
        ipc_msg_t msg = { .type = IPC_MSG_SET_CC_ENABLE, .value = 1 };
        ecu_state_t reply;
        int r = MsgSend(g_ipc_coid, &msg, sizeof(msg), &reply, sizeof(reply));
        if (r == EOK)
            printf("[IPC] self-IPC: CC enabled=%d active=%d speed=%d target=%d\n",
                   reply.cc_enabled, reply.cc_active,
                   reply.vehicle_speed_kph, reply.cc_target_kph);
    }

    pthread_join(t_ipc,      NULL);
    pthread_join(t_doip,     NULL);
    pthread_join(t_someip,   NULL);
    pthread_join(t_sd,       NULL);
    pthread_join(t_consumer, NULL);
    return 0;
}
