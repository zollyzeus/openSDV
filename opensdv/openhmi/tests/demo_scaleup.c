/*
 * demo_scaleup.c — end-to-end proof of the openHMI scale-up: a Deck/Card-composed gear
 * indicator, a Zone-placed blinking TellTale with a chime, all rendered at 800x480 (not the
 * original 640x480), on real QEMU versatilepb hardware. Verified by
 * opensdv/tests/test_openhmi_scaleup_demo.py via screendump + WAV/FFT audio capture — the same
 * techniques used to verify the rest of this library, not a simulated/mocked check.
 *
 * Timeline (one tick is ~1ms of busy-wait, matching every other vECU main.c in this project):
 *   t=0ms     gear deck shows card "P"
 *   t=1500ms  gear deck switches to card "D"
 *   t=3000ms  the low-fuel tell-tale activates in zone 1 (blinking, "low_fuel" chime once)
 */
#include "bitmap.h"
#include "canvas.h"
#include "chimes_catalog.h"
#include "deck.h"
#include "text.h"
#include "telltale.h"
#include "widgets.h"
#include "zone.h"
#include "backend_pl110.h"
#include "audio.h"

#define FB_BASE 0x05000000UL

/* ── Gear indicator: a Deck with 3 cards (P / D / N), each a colored panel + letter. ──────── */
static const HmiElement gear_card_p[] = {
    { .type = HMI_ELEM_RECT, .x = 20, .y = 20, .w = 120, .h = 120, .color = HMI_COL_INACTIVE },
    { .type = HMI_ELEM_TEXT, .x = 60, .y = 60, .color = HMI_COL_WHITE, .scale = 4, .text = "P" },
};
static const HmiElement gear_card_d[] = {
    { .type = HMI_ELEM_RECT, .x = 20, .y = 20, .w = 120, .h = 120, .color = HMI_COL_ACTIVE },
    { .type = HMI_ELEM_TEXT, .x = 60, .y = 60, .color = HMI_COL_WHITE, .scale = 4, .text = "D" },
};
static const HmiElement gear_card_n[] = {
    { .type = HMI_ELEM_RECT, .x = 20, .y = 20, .w = 120, .h = 120, .color = HMI_COL_OVERRIDE },
    { .type = HMI_ELEM_TEXT, .x = 60, .y = 60, .color = HMI_COL_WHITE, .scale = 4, .text = "N" },
};
static const HmiCard gear_cards[] = {
    { gear_card_p, 2 },
    { gear_card_d, 2 },
    { gear_card_n, 2 },
};

/* ── A simple 16x16 placeholder "fuel pump" tell-tale icon (no PNG asset pipeline here; a real
 * icon would come from tools/png_to_hmi_bitmap.py, demonstrated separately). ──────────────── */
static const HmiPixel fuel_icon_px[16 * 16] = {
#define X HMI_COL_WARN
#define T 0xF81F
    T,T,T,T,T,T,X,X,X,X,T,T,T,T,T,T,
    T,T,T,T,X,X,X,X,X,X,X,X,T,T,T,T,
    T,T,T,X,X,T,T,T,T,T,T,X,X,T,T,T,
    T,T,X,X,T,T,T,T,T,T,T,T,X,X,T,T,
    T,T,X,T,T,T,T,T,T,T,T,T,T,X,T,T,
    T,X,X,T,T,T,T,T,T,T,T,T,T,X,X,T,
    T,X,T,T,T,T,T,T,T,T,T,T,T,T,X,T,
    T,X,T,T,T,T,T,T,T,T,T,T,T,T,X,T,
    T,X,T,T,T,T,T,T,T,T,T,T,T,T,X,T,
    T,X,T,T,T,T,T,T,T,T,T,T,T,T,X,T,
    T,X,X,T,T,T,T,T,T,T,T,T,T,X,X,T,
    T,T,X,X,T,T,T,T,T,T,T,T,X,X,T,T,
    T,T,T,X,X,X,X,X,X,X,X,X,X,T,T,T,
    T,T,T,T,T,T,T,T,T,T,T,T,T,T,T,T,
    T,T,T,T,T,T,T,T,T,T,T,T,T,T,T,T,
    T,T,T,T,T,T,T,T,T,T,T,T,T,T,T,T,
#undef X
#undef T
};
static const HmiBitmap fuel_icon = { 16, 16, fuel_icon_px, 1, 0xF81F };

static const HmiZone zones[] = { { 1, 700, 20 } };

static const HmiTellTaleSpec low_fuel_spec = {
    &fuel_icon, /*zone_id=*/1, /*blinking=*/1, /*duty_cycle=*/0.5f,
    &HMI_CHIME_LOW_FUEL, HMI_CHIME_ONCE, /*duration_ms=*/0, /*interval_ms=*/0,
};

static void delay_ticks(int n)
{
    for (volatile int i = 0; i < n; i++) { }
}

int main(void)
{
    HmiCanvas c = hmi_pl110_init_res(FB_BASE, 800, 480, HMI_COL_BG);
    hmi_audio_init();

    HmiDeck gear;
    hmi_deck_init(&gear, gear_cards, 3);
    hmi_deck_set_card(&gear, 0);

    HmiTellTale tt = {0};
    uint32_t now_ms = 0;
    int tt_activated = 0;

    hmi_draw_string(&c, 20, 400, "OPENHMI SCALE-UP DEMO: 800x480, DECK/CARD, ZONE TELLTALE, CHIME",
                     HMI_COL_TITLE, 1);

    for (;;) {
        /* Redraw only every 50ms, not every tick. A continuous tight redraw loop spends nearly
         * all wall-clock time mid-draw, so a QEMU `screendump` (which reads guest RAM live,
         * without pausing the vCPU) can catch a genuinely torn intermediate frame — confirmed by
         * bisecting this exact demo down to a minimal repro. Every other vECU main.c in this
         * project only redraws when new input data actually arrives (UART bytes), which leaves
         * the CPU idle between redraws almost all the time and never showed this; a periodic
         * animation loop like this one needs an explicit pace instead for the same reason. All
         * pixel writes for a given frame still complete BEFORE anything that might block (the
         * chime trigger below calls hmi_audio_tone(), which blocks for the melody's duration) —
         * a screendump taken mid-chime must still see a complete frame from the last redraw. */
        if (now_ms % 50 == 0) {
            hmi_fill_rect(&c, 0, 0, 200, 200, HMI_COL_BG);  /* clear the gear area before redraw */
            hmi_deck_render(&c, &gear);

            hmi_fill_rect(&c, 700, 20, 16, 16, HMI_COL_BG);  /* clear the telltale zone before redraw */
            hmi_telltale_render(&c, &tt, zones, 1, now_ms);
        }

        if (now_ms == 1500)
            hmi_deck_set_card(&gear, 1);

        if (now_ms >= 3000 && !tt_activated) {
            hmi_telltale_activate(&tt, &low_fuel_spec, now_ms, 8000);  /* blocking: plays the chime */
            tt_activated = 1;
        }
        hmi_telltale_service(&tt, now_ms, 8000);  /* also blocking when a repeat is due */

        delay_ticks(20000);  /* ~1ms, matching every other vECU main.c in this project */
        now_ms += 1;
    }
    return 0;
}
