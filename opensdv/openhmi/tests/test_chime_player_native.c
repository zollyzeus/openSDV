/*
 * Native (host-compiled) tests for chime_player.c (portable chime scheduling, linked against the
 * audio_stub.c test double instead of the real PL041 driver) and deck.c/bitmap.c/zone.c/
 * telltale.c (also architecture-independent).
 *
 * Run via: gcc -I.. -o test_chime_player_native test_chime_player_native.c audio_stub.c \
 *              ../chime_player.c ../chimes_catalog.c ../deck.c ../bitmap.c ../zone.c \
 *              ../telltale.c ../canvas.c ../text.c ../widgets.c -lm
 *          ./test_chime_player_native
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "audio.h"
#include "audio_stub.h"
#include "bitmap.h"
#include "chimes_catalog.h"
#include "deck.h"
#include "telltale.h"
#include "zone.h"

static void test_chime_once(void)
{
    hmi_audio_stub_reset();
    hmi_chime_play_once(&HMI_CHIME_SEATBELT, 8000);
    assert(g_audio_call_count == 5);  /* seatbelt has 5 notes (incl. 2 rests) */
    assert(g_audio_calls[0].freq_hz == 700);
    assert(g_audio_calls[1].is_silence);
    assert(g_audio_calls[4].freq_hz == 1100);
    printf("test_chime_once OK\n");
}

static void test_chime_trigger_once_type(void)
{
    hmi_audio_stub_reset();
    HmiChimePlayer player = {0};
    hmi_chime_trigger(&player, &HMI_CHIME_BLINKER, HMI_CHIME_ONCE, 0, 0, 500, 8000);
    assert(g_audio_call_count == 1);  /* played immediately */
    assert(player.active == 0);       /* ONCE has nothing left to do: deactivates right away so
                                          a later service() call can't repeat it */

    hmi_audio_stub_reset();
    hmi_chime_service(&player, 10000, 8000);  /* long after next_due_ms: must NOT replay */
    assert(g_audio_call_count == 0);
    printf("test_chime_trigger_once_type OK\n");
}

static void test_chime_twice_type_repeats_once_then_stops(void)
{
    hmi_audio_stub_reset();
    HmiChimePlayer player = {0};
    hmi_chime_trigger(&player, &HMI_CHIME_LOW_FUEL, HMI_CHIME_TWICE, 0, 0, 300, 8000);
    assert(g_audio_call_count == 3);  /* first play: 3 notes */
    assert(player.active == 1);

    hmi_audio_stub_reset();
    hmi_chime_service(&player, 100, 8000);  /* too soon: interval is 300ms */
    assert(g_audio_call_count == 0);

    hmi_chime_service(&player, 350, 8000);  /* now due: second play */
    assert(g_audio_call_count == 3);
    assert(player.active == 0);  /* TWICE is done after the second play */

    hmi_audio_stub_reset();
    hmi_chime_service(&player, 10000, 8000);  /* inactive now: no further calls */
    assert(g_audio_call_count == 0);
    printf("test_chime_twice_type_repeats_once_then_stops OK\n");
}

static void test_chime_continuous_repeats_until_duration_elapses(void)
{
    hmi_audio_stub_reset();
    HmiChimePlayer player = {0};
    hmi_chime_trigger(&player, &HMI_CHIME_BLINKER, HMI_CHIME_CONTINUOUS, 0,
                       /*duration_ms=*/1000, /*interval_ms=*/400, 8000);
    assert(g_audio_call_count == 1);

    hmi_audio_stub_reset();
    hmi_chime_service(&player, 400, 8000);
    assert(g_audio_call_count == 1);
    assert(player.active == 1);

    hmi_audio_stub_reset();
    hmi_chime_service(&player, 800, 8000);
    assert(g_audio_call_count == 1);
    assert(player.active == 1);

    hmi_chime_service(&player, 1200, 8000);  /* duration_ms=1000 elapsed: must stop, no more plays */
    assert(player.active == 0);
    printf("test_chime_continuous_repeats_until_duration_elapses OK\n");
}

static void test_chime_continuous_indefinite_when_duration_zero(void)
{
    HmiChimePlayer player = {0};
    hmi_chime_trigger(&player, &HMI_CHIME_BLINKER, HMI_CHIME_CONTINUOUS, 0,
                       /*duration_ms=*/0, /*interval_ms=*/400, 8000);
    hmi_chime_service(&player, 100000, 8000);  /* far in the future: still active, duration_ms==0 */
    assert(player.active == 1);
    hmi_chime_stop(&player);
    assert(player.active == 0);
    printf("test_chime_continuous_indefinite_when_duration_zero OK\n");
}

/* ── Deck/Card ────────────────────────────────────────────────────────── */

static void test_deck_card_selection_and_render(void)
{
    HmiPixel buf[64 * 64];
    HmiCanvas c = { 64, 64, buf };
    hmi_fill(&c, 0);

    static const HmiElement card1_elems[] = {
        { .type = HMI_ELEM_RECT, .x = 0, .y = 0, .w = 10, .h = 10, .color = HMI_COL_WARN },
    };
    static const HmiElement card2_elems[] = {
        { .type = HMI_ELEM_RECT, .x = 20, .y = 20, .w = 10, .h = 10, .color = HMI_COL_ACTIVE },
    };
    static const HmiCard cards[] = {
        { NULL, 0 },
        { card1_elems, 1 },
        { card2_elems, 1 },
    };
    HmiDeck deck;
    hmi_deck_init(&deck, cards, 3);
    assert(deck.current_card == 0);

    hmi_deck_set_card(&deck, 1);
    hmi_deck_render(&c, &deck);
    assert(buf[0] == HMI_COL_WARN);
    assert(buf[20 * 64 + 20] == 0);  /* card2's rect not drawn */

    hmi_fill(&c, 0);
    hmi_deck_set_card(&deck, 2);
    hmi_deck_render(&c, &deck);
    assert(buf[0] == 0);
    assert(buf[20 * 64 + 20] == HMI_COL_ACTIVE);

    /* out-of-range clamps */
    int clamped = hmi_deck_set_card(&deck, 99);
    assert(clamped == 2);
    clamped = hmi_deck_set_card(&deck, -5);
    assert(clamped == 0);
    printf("test_deck_card_selection_and_render OK\n");
}

/* ── Bitmap ───────────────────────────────────────────────────────────── */

static void test_bitmap_draw_with_transparency(void)
{
    HmiPixel buf[16 * 16];
    HmiCanvas c = { 16, 16, buf };
    hmi_fill(&c, 0x1234);

    static const HmiPixel icon_px[4] = { 0xFFFF, 0xF81F, 0xABCD, 0xF81F };
    static const HmiBitmap icon = { 2, 2, icon_px, 1, 0xF81F };

    hmi_draw_bitmap(&c, 0, 0, &icon);
    assert(buf[0] == 0xFFFF);          /* opaque pixel drawn */
    assert(buf[1] == 0x1234);          /* transparent-key pixel skipped: background shows through */
    assert(buf[c.width + 0] == 0xABCD);
    assert(buf[c.width + 1] == 0x1234);
    printf("test_bitmap_draw_with_transparency OK\n");
}

/* ── Zone ─────────────────────────────────────────────────────────────── */

static void test_zone_lookup(void)
{
    static const HmiZone zones[] = { {1, 400, 40}, {2, 550, 40}, {3, 700, 40} };
    int x = -1, y = -1;
    assert(hmi_zone_lookup(zones, 3, 2, &x, &y) == 1);
    assert(x == 550 && y == 40);
    assert(hmi_zone_lookup(zones, 3, 99, &x, &y) == 0);
    printf("test_zone_lookup OK\n");
}

/* ── TellTale ─────────────────────────────────────────────────────────── */

static void test_telltale_activate_renders_and_chimes(void)
{
    hmi_audio_stub_reset();
    HmiPixel buf[64 * 64];
    HmiCanvas c = { 64, 64, buf };
    hmi_fill(&c, 0);

    static const HmiPixel icon_px[4] = { 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF };
    static const HmiBitmap icon = { 2, 2, icon_px, 0, 0 };
    static const HmiZone zones[] = { {1, 10, 10} };
    static const HmiTellTaleSpec spec = {
        &icon, 1, /*blinking=*/0, 0.5f, &HMI_CHIME_ENGINE_CHECK, HMI_CHIME_ONCE, 0, 0,
    };

    HmiTellTale tt = {0};
    hmi_telltale_activate(&tt, &spec, 0, 8000);
    assert(g_audio_call_count == 1);  /* chime played on activation */

    hmi_telltale_render(&c, &tt, zones, 1, 0);
    assert(buf[10 * 64 + 10] == 0xFFFF);

    hmi_telltale_deactivate(&tt);
    hmi_fill(&c, 0);
    hmi_telltale_render(&c, &tt, zones, 1, 0);
    assert(buf[10 * 64 + 10] == 0);  /* nothing drawn once deactivated */
    printf("test_telltale_activate_renders_and_chimes OK\n");
}

static void test_telltale_blinking_duty_cycle(void)
{
    HmiPixel buf[64 * 64];
    HmiCanvas c = { 64, 64, buf };

    static const HmiPixel icon_px[1] = { 0xFFFF };
    static const HmiBitmap icon = { 1, 1, icon_px, 0, 0 };
    static const HmiZone zones[] = { {1, 5, 5} };
    static const HmiTellTaleSpec spec = {
        &icon, 1, /*blinking=*/1, /*duty_cycle=*/0.3f, NULL, HMI_CHIME_ONCE, 0, 0,
    };
    HmiTellTale tt = {0};
    hmi_telltale_activate(&tt, &spec, 0, 8000);

    hmi_fill(&c, 0);
    hmi_telltale_render(&c, &tt, zones, 1, /*now_ms=*/100);  /* within "on" window (< 300ms) */
    assert(buf[5 * 64 + 5] == 0xFFFF);

    hmi_fill(&c, 0);
    hmi_telltale_render(&c, &tt, zones, 1, /*now_ms=*/500);  /* "off" window */
    assert(buf[5 * 64 + 5] == 0);
    printf("test_telltale_blinking_duty_cycle OK\n");
}

int main(void)
{
    test_chime_once();
    test_chime_trigger_once_type();
    test_chime_twice_type_repeats_once_then_stops();
    test_chime_continuous_repeats_until_duration_elapses();
    test_chime_continuous_indefinite_when_duration_zero();
    test_deck_card_selection_and_render();
    test_bitmap_draw_with_transparency();
    test_zone_lookup();
    test_telltale_activate_renders_and_chimes();
    test_telltale_blinking_duty_cycle();
    printf("OK\n");
    return 0;
}
