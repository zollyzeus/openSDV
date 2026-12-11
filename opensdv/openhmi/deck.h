#pragma once
#include "canvas.h"
#include "widgets.h"

/*
 * Deck/Card composition engine — openHMI's answer to the "Decks and Cards" authoring model used
 * by Altia-style HMI tools (and by this project's own PyQt reference, PyQtClusterDemo's
 * workshop3_1.py, which structures its whole dashboard this way: DECK_GRAPHICS is a dict of
 * deck -> {card_index: [elements]}).
 *
 * A Deck is one region/signal of the dashboard (the gear indicator, the speed readout, a turn
 * icon). A Card is one discrete visual state of that deck (gear P vs D vs N vs R; "no warning"
 * vs "warning active"). Exactly one card is shown at a time, selected by an integer index that
 * the application sets from a signal value — e.g. `hmi_deck_set_card(&gear_deck, cc_state)`.
 * Each card is a flat list of typed elements (image/text/gauge/bar/lamp), each with its own
 * position — the same shape PyQtClusterDemo's element dicts use (`{"type": "image", "x":...,
 * "y":...}` etc.), just as a static C struct instead of a Python dict, since this runs on
 * bare-metal targets with no interpreter or dynamic allocation.
 *
 * This is pure composition: it owns no drawing primitives of its own, only arranges calls into
 * canvas.h/text.h/widgets.h. A deck never allocates — every Card/Element array is caller-owned
 * (typically a `static const` table), so the whole engine works unmodified on a freestanding
 * target with no heap.
 */

typedef enum {
    HMI_ELEM_TEXT,         /* static or dynamic text (the app updates `text` before rendering) */
    HMI_ELEM_BITMAP,       /* an icon/image — see bitmap.h */
    HMI_ELEM_GAUGE_FILL,   /* draws an already hmi_gauge_init()'d gauge's fill ring */
    HMI_ELEM_GAUGE_NEEDLE,
    HMI_ELEM_BAR,
    HMI_ELEM_LAMP,
    HMI_ELEM_RECT,         /* a plain filled rectangle (backgrounds, panels, dividers) */
} HmiElementType;

typedef struct {
    HmiElementType type;
    int x, y;               /* RECT/BITMAP: top-left. TEXT: baseline-left. GAUGE/BAR/LAMP: ignored
                                (those widgets carry their own geometry already). */
    int w, h;                /* RECT size; BAR size; LAMP size */
    HmiPixel color;          /* primary color: text/rect fill/lamp-on/gauge-fill */
    HmiPixel color2;         /* secondary color: lamp-off/bar-track */
    int scale;                /* TEXT only: font scale */
    const char *text;         /* TEXT only */
    const void *bitmap;        /* BITMAP only: an HmiBitmap* (see bitmap.h), void* to avoid a
                                   circular include */
    const HmiGauge *gauge;     /* GAUGE_FILL/GAUGE_NEEDLE only */
    float value, min_value, max_value;  /* GAUGE/BAR current value + range */
    const char *label;          /* LAMP only */
} HmiElement;

typedef struct {
    const HmiElement *elements;
    int count;
} HmiCard;

typedef struct {
    const HmiCard *cards;     /* cards[0] is conventionally "nothing shown" (count==0) */
    int card_count;
    int current_card;         /* set by hmi_deck_set_card(); 0 if never set */
} HmiDeck;

void hmi_deck_init(HmiDeck *deck, const HmiCard *cards, int card_count);

/* Clamps to [0, card_count). Returns the resulting (possibly clamped) index. */
int hmi_deck_set_card(HmiDeck *deck, int card_index);

/* Draws the deck's current card onto `c`. */
void hmi_deck_render(HmiCanvas *c, const HmiDeck *deck);
