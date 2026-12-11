/* Reads "<can-id> <hex-bytes>" lines on stdin, decodes each frame with the IC decoder and prints the
 * decoded fields as "name=value". Used by opensdv/tests/test_ic_can_decode_extended.py, which builds
 * the frames from the DBC with cantools so the check is independent of the decoder's own bit layout. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "can_decode.h"

int main(void)
{
    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        unsigned id; char hex[64] = {0};
        if (sscanf(line, "%u %63s", &id, hex) != 2) continue;
        CanFrameType fr; memset(&fr, 0, sizeof fr);
        fr.id = id; fr.dlc = (uint8)(strlen(hex) / 2);
        for (unsigned i = 0; i < fr.dlc; i++) { unsigned b; sscanf(hex + 2 * i, "%2x", &b); fr.data[i] = (uint8)b; }
        IcSignals s; memset(&s, 0, sizeof s);
        int ok = Can_DecodeFrame(&fr, &s);
        printf("id=%u ok=%d", id, ok);
#define P(f) printf(" " #f "=%d", (int)s.f)
        P(tt_mask2); P(nav_mode); P(nav_speed_limit); P(nav_eta_s); P(nav_distance_m);
        P(ev_range_km); P(ev_ready); P(ev_regen_kw);
        P(hvac_setpoint_c); P(hvac_fan_speed); P(hvac_ac_on); P(ambient_temp_c);
        P(ldw_left); P(ldw_right); P(lka_active); P(lane_offset_cm); P(lane_conf_pct);
        P(media_source); P(media_play); P(media_volume); P(media_track_id);
        P(warn_active); P(warn_priority); P(warn_code); P(warn_blink); P(warn_category); P(warn_count); P(warn_index);
        P(trip_dist_m); P(trip_avg_kph); P(trip_fuel_dL); P(trip_time_s);
        P(svc_due_km); P(oil_life_pct); P(next_svc_type);
        P(sbelt_driver); P(sbelt_pass); P(door_fl); P(door_fr); P(door_rl); P(door_rr); P(trunk_open); P(airbag_fault);
        P(odometer_km); P(heading_deg);
        printf(" rpm=%d\n", (int)s.rpm);
    }
    return 0;
}
