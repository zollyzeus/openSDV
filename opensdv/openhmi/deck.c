#include "deck.h"
#include "bitmap.h"
#include "text.h"

void hmi_deck_init(HmiDeck *deck, const HmiCard *cards, int card_count)
{
    deck->cards = cards;
    deck->card_count = card_count;
    deck->current_card = 0;
}

int hmi_deck_set_card(HmiDeck *deck, int card_index)
{
    if (card_index < 0) card_index = 0;
    if (card_index >= deck->card_count) card_index = deck->card_count - 1;
    deck->current_card = card_index;
    return card_index;
}

static void render_element(HmiCanvas *c, const HmiElement *e)
{
    switch (e->type) {
        case HMI_ELEM_TEXT:
            hmi_draw_string(c, e->x, e->y, e->text, e->color, e->scale > 0 ? e->scale : 1);
            break;
        case HMI_ELEM_BITMAP:
            hmi_draw_bitmap(c, e->x, e->y, (const HmiBitmap *)e->bitmap);
            break;
        case HMI_ELEM_GAUGE_FILL:
            hmi_gauge_draw_fill(c, e->gauge, e->value, e->min_value, e->max_value,
                                 e->color, e->color2);
            break;
        case HMI_ELEM_GAUGE_NEEDLE:
            hmi_gauge_draw_needle(c, e->gauge, e->value, e->min_value, e->max_value,
                                   e->color, e->color, e->color2);
            break;
        case HMI_ELEM_BAR:
            hmi_bar_draw(c, e->x, e->y, e->w, e->h, e->value, e->min_value, e->max_value,
                         e->color, e->color2);
            break;
        case HMI_ELEM_LAMP:
            hmi_lamp_draw(c, e->x, e->y, e->w, e->h, e->label, e->value != 0.0f,
                          e->color, e->color2, HMI_COL_WHITE, HMI_COL_GREY);
            break;
        case HMI_ELEM_RECT:
            hmi_fill_rect(c, e->x, e->y, e->w, e->h, e->color);
            break;
    }
}

void hmi_deck_render(HmiCanvas *c, const HmiDeck *deck)
{
    if (deck->current_card < 0 || deck->current_card >= deck->card_count)
        return;
    const HmiCard *card = &deck->cards[deck->current_card];
    for (int i = 0; i < card->count; i++)
        render_element(c, &card->elements[i]);
}
