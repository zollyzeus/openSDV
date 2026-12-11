#pragma once

/*
 * Named placement zones — decouples "which icon" from "where it renders," the same role
 * PyQtClusterDemo's ZONE_COORDINATES table plays for its tell-tale strip. A zone table is just
 * `static const HmiZone MY_ZONES[] = {{1, 400, 40}, {2, 550, 40}, ...}`; multiple tell-tales can
 * share a zone id (only one is ever shown there at a time), so the layout of a warning-light
 * cluster is a data change, not a code change.
 */
typedef struct {
    int id;
    int x, y;
} HmiZone;

/* Returns 1 and fills *x,*y if zone_id is found in zones[0..count), else returns 0. */
int hmi_zone_lookup(const HmiZone *zones, int count, int zone_id, int *x, int *y);
