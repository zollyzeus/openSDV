#include "animation.h"

float hmi_anim_step(HmiAnim *a)
{
    float delta = a->target - a->current;
    /* Skip tiny residuals to avoid floating-point drift accumulating forever */
    if (delta < 0.01f && delta > -0.01f) {
        a->current = a->target;
    } else {
        a->current += delta * a->tau;
    }
    return a->current;
}

void hmi_anim_snap(HmiAnim *a)
{
    a->current = a->target;
}

void hmi_card_anim_set(HmiCardAnim *a, int card)
{
    if (card == a->current_card && a->blank_ticks == 0) return;
    if (card == a->next_card && a->blank_ticks > 0) return;
    a->next_card   = card;
    a->blank_ticks = a->blank_duration;
}

int hmi_card_anim_step(HmiCardAnim *a)
{
    if (a->blank_ticks > 0) {
        a->blank_ticks--;
        if (a->blank_ticks == 0)
            a->current_card = a->next_card;
        return -1;  /* show blank */
    }
    return a->current_card;
}
