/*
 * qnx_ecu_client.c — QNX name_open client for the openSDV cruise-control ECU.
 *
 * Demonstrates the client half of QNX native IPC:
 *   name_open("opensdv/cruise_ecu", 0)  — locate the ECU's channel via GNS
 *   MsgSend(coid, &req, &reply)         — synchronous request/reply
 *
 * The ECU registers "opensdv/cruise_ecu" with name_attach() on startup.
 * This client queries it with IPC_MSG_GET_STATE and prints the live vehicle
 * state without DoIP or SOME/IP — pure QNX IPC, single round-trip.
 *
 * Build (on QNX SDP 8.0):
 *   qcc -o qnx_ecu_client qnx_ecu_client.c
 *
 * Usage:
 *   ./qnx_ecu_client          # query once
 *   ./qnx_ecu_client --watch  # poll every 500 ms
 */

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>

#include <sys/neutrino.h>
#include <sys/dispatch.h>
#include <sys/stat.h>

/* ------------------------------------------------------------------ */
/* Shared ECU state layout (must match qnx_cruise_ecu.c exactly)      */
/* ------------------------------------------------------------------ */
typedef struct {
    uint16_t vehicle_speed_kph;
    uint16_t cc_target_kph;
    uint8_t  cc_enabled;
    uint8_t  cc_active;
    uint8_t  nav_mode;
    uint8_t  nav_speed_limit_kph;
    uint16_t nav_eta_s;
    uint16_t ev_range_km;
    uint8_t  ev_ready;
    int8_t   ev_regen_kw;
    uint8_t  hvac_setpoint_c;
    uint8_t  hvac_fan_speed;
    uint8_t  hvac_ac_on;
} ecu_state_t;

/* QNX IPC message types — must match qnx_cruise_ecu.c */
#define IPC_MSG_GET_STATE  0x0103

typedef struct {
    struct _pulse hdr;
    uint16_t type;
    uint16_t value;
} ipc_msg_t;

/* ------------------------------------------------------------------ */
/* Query the ECU once; returns 0 on success, -1 on error              */
/* ------------------------------------------------------------------ */
static int query_ecu(int coid, ecu_state_t *out)
{
    ipc_msg_t req = { .type = IPC_MSG_GET_STATE, .value = 0 };
    ecu_state_t reply;

    int r = MsgSend(coid, &req, sizeof(req), &reply, sizeof(reply));
    if (r == -1) {
        perror("MsgSend");
        return -1;
    }
    *out = reply;
    return 0;
}

static void print_state(const ecu_state_t *s)
{
    printf("  speed:      %u km/h\n", s->vehicle_speed_kph);
    printf("  CC:         %s  (target %u km/h)\n",
           s->cc_active ? "ACTIVE" : (s->cc_enabled ? "ENABLED" : "OFF"),
           s->cc_target_kph);
    printf("  nav_mode:   %u  speed-limit %u km/h  ETA %u s\n",
           s->nav_mode, s->nav_speed_limit_kph, s->nav_eta_s);
    printf("  EV range:   %u km  ready=%u  regen=%d kW\n",
           s->ev_range_km, s->ev_ready, s->ev_regen_kw);
    printf("  HVAC:       %u°C  fan=%u  AC=%u\n",
           s->hvac_setpoint_c, s->hvac_fan_speed, s->hvac_ac_on);
}

int main(int argc, char *argv[])
{
    int watch = (argc > 1 && strcmp(argv[1], "--watch") == 0);

    printf("openSDV QNX ECU client — connecting via name_open(\"opensdv/cruise_ecu\")\n\n");

    /* Show that GNS entry exists as a filesystem node under /dev/name/global/
     * before connecting — demonstrates the QNX namespace is a real FS path */
    printf("GNS lookup: /dev/name/global/opensdv/cruise_ecu ... ");
    struct stat ns_stat;
    if (stat("/dev/name/global/opensdv/cruise_ecu", &ns_stat) == 0)
        printf("FOUND (ino=%llu)\n", (unsigned long long)ns_stat.st_ino);
    else
        printf("not yet visible (ECU may still be starting)\n");

    /* Locate the ECU channel by its GNS-registered name */
    int coid = name_open("opensdv/cruise_ecu", 0);
    if (coid == -1) {
        fprintf(stderr,
            "name_open failed (%s).\n"
            "Is qnx_cruise_ecu running?  "
            "Check: ls /dev/name/global/opensdv/\n", strerror(errno));
        return 1;
    }

    /* Report which server process owns this channel — confirms GNS resolution */
    struct _server_info sinfo;
    if (ConnectServerInfo(0, coid, &sinfo) != -1)
        printf("Connected (coid=%d) → server pid=%d chid=%d\n\n",
               coid, sinfo.pid, sinfo.chid);
    else
        printf("Connected (coid=%d)\n\n", coid);

    do {
        ecu_state_t st;
        if (query_ecu(coid, &st) == 0)
            print_state(&st);
        if (watch) {
            printf("\n");
            usleep(500000);
        }
    } while (watch);

    name_close(coid);
    return 0;
}
