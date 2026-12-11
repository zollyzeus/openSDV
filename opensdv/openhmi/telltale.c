#include "telltale.h"
#include <stddef.h>

void hmi_telltale_activate(HmiTellTale *tt, const HmiTellTaleSpec *spec, uint32_t now_ms,
                            int16_t chime_amplitude)
{
    tt->spec = spec;
    tt->activated_at_ms = now_ms;
    if (spec->chime != NULL) {
        hmi_chime_trigger(&tt->chime_player, spec->chime, spec->chime_type, now_ms,
                           spec->chime_duration_ms, spec->chime_interval_ms, chime_amplitude);
    } else {
        tt->chime_player.active = 0;
    }
}

void hmi_telltale_deactivate(HmiTellTale *tt)
{
    tt->spec = NULL;
    hmi_chime_stop(&tt->chime_player);
}

void hmi_telltale_service(HmiTellTale *tt, uint32_t now_ms, int16_t chime_amplitude)
{
    if (tt->spec == NULL)
        return;
    hmi_chime_service(&tt->chime_player, now_ms, chime_amplitude);
}

void hmi_telltale_render(HmiCanvas *c, const HmiTellTale *tt, const HmiZone *zones,
                          int zone_count, uint32_t now_ms)
{
    if (tt->spec == NULL)
        return;

    if (tt->spec->blinking) {
        uint32_t phase_ms = now_ms % 1000u;
        uint32_t on_ms = (uint32_t)(tt->spec->duty_cycle * 1000.0f);
        if (phase_ms >= on_ms)
            return;  /* blink "off" phase: draw nothing */
    }

    int x, y;
    if (!hmi_zone_lookup(zones, zone_count, tt->spec->zone_id, &x, &y))
        return;

    hmi_draw_bitmap(c, x, y, tt->spec->bitmap);
}
