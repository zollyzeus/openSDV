#include "zone.h"

int hmi_zone_lookup(const HmiZone *zones, int count, int zone_id, int *x, int *y)
{
    for (int i = 0; i < count; i++) {
        if (zones[i].id == zone_id) {
            *x = zones[i].x;
            *y = zones[i].y;
            return 1;
        }
    }
    return 0;
}
