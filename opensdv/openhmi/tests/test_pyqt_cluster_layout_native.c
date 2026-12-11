/*
 * Native (host-compiled) checks that pyqt_cluster_layout.c/pyqt_cluster_icons.c faithfully match
 * PyQtClusterDemo's workshop3_1.py (BG_RESOLUTION, ZONE_COORDINATES, the gear DECK_GRAPHICS
 * entries, and the TELL_TALES table) — not just "compiles," but the actual real-world numbers.
 *
 * Run via: gcc -I.. -o test_pyqt_cluster_layout_native test_pyqt_cluster_layout_native.c \
 *              ../pyqt_cluster_layout.c ../pyqt_cluster_icons.c ../chimes_catalog.c \
 *              ../deck.c ../bitmap.c ../zone.c ../telltale.c ../chime_player.c \
 *              ../canvas.c ../text.c ../widgets.c ../tests/audio_stub.c -lm
 *          ./test_pyqt_cluster_layout_native
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "pyqt_cluster_layout.h"
#include "pyqt_cluster_icons.h"

static void test_resolution_matches_pyqtclusterdemo(void)
{
    /* workshop3_1.py: BG_RESOLUTION = (1920, 720) */
    assert(HMI_CLUSTER_WIDTH == 1920);
    assert(HMI_CLUSTER_HEIGHT == 720);
    printf("test_resolution_matches_pyqtclusterdemo OK\n");
}

static void test_zone_coordinates_match_reference(void)
{
    /* ZONE_COORDINATES: id -> (x, 40), ids 1-7 at x = 400 + 150*(id-1) */
    for (int i = 0; i < HMI_CLUSTER_ZONE_COUNT; i++) {
        const HmiZone *z = &HMI_CLUSTER_ZONES[i];
        assert(z->id == i + 1);
        assert(z->x == 400 + 150 * i);
        assert(z->y == 40);
    }
    printf("test_zone_coordinates_match_reference OK\n");
}

static void test_gear_cards_use_real_icons_at_real_positions(void)
{
    /* DECK_GRAPHICS 7-10, card "1": P1@(100,40) D1@(160,40) N1@(220,40) R1@(280,40) */
    struct { const HmiBitmap *bmp; int x; } expected[] = {
        { &gear_p1_bitmap, 100 }, { &gear_d1_bitmap, 160 },
        { &gear_n1_bitmap, 220 }, { &gear_r1_bitmap, 280 },
    };
    for (int i = 0; i < 4; i++) {
        const HmiCard *card = &HMI_CLUSTER_GEAR_CARDS[i];
        assert(card->count == 1);
        assert(card->elements[0].type == HMI_ELEM_BITMAP);
        assert(card->elements[0].bitmap == expected[i].bmp);
        assert(card->elements[0].x == expected[i].x);
        assert(card->elements[0].y == 40);
    }
    printf("test_gear_cards_use_real_icons_at_real_positions OK\n");
}

static void test_gear_icon_dimensions_match_source_pngs(void)
{
    /* PNG dimensions read directly from the real PyQtClusterDemo/Images files. */
    assert(gear_p1_bitmap.width == 27 && gear_p1_bitmap.height == 36);
    assert(gear_d1_bitmap.width == 30 && gear_d1_bitmap.height == 36);
    assert(gear_n1_bitmap.width == 29 && gear_n1_bitmap.height == 36);
    assert(gear_r1_bitmap.width == 30 && gear_r1_bitmap.height == 36);
    printf("test_gear_icon_dimensions_match_source_pngs OK\n");
}

static void test_telltale_table_matches_reference_ids(void)
{
    /* TELL_TALES 51,52,53,54,56,57,58,59,60,61 (+55): zone id, blink flag, chime presence in
     * the same order the reference table defines them. */
    struct { const HmiBitmap *bmp; int zone; int blink; int has_chime; } expected[] = {
        { &tt_low_oil_level_bitmap, 2, 0, 1 },      /* 51 */
        { &tt_airbag_enabled_bitmap, 1, 0, 0 },     /* 52 */
        { &tt_battery_low_1_bitmap, 2, 1, 1 },      /* 53 */
        { &tt_hazard_bitmap, 4, 0, 1 },             /* 54 */
        { &tt_seatbelt_1_bitmap, 1, 0, 1 },         /* 55 */
        { &tt_low_fuel_warning_bitmap, 2, 0, 1 },   /* 56 */
        { &tt_low_beam_1_bitmap, 7, 0, 0 },         /* 57 */
        { &tt_high_beam_bitmap, 6, 0, 0 },          /* 58 */
        { &tt_left_turn_bitmap, 3, 1, 1 },          /* 59 */
        { &tt_right_turn_bitmap, 5, 1, 1 },         /* 60 */
        { &tt_eng_temp_low_bitmap, 2, 1, 0 },       /* 61 */
    };
    for (int i = 0; i < 11; i++) {
        const HmiTellTaleSpec *s = &HMI_CLUSTER_TELLTALES[i];
        assert(s->bitmap == expected[i].bmp);
        assert(s->zone_id == expected[i].zone);
        assert(s->blinking == expected[i].blink);
        assert((s->chime != NULL) == expected[i].has_chime);
    }
    /* 54 (Hazard) and 59/60 (turn signals) all use the "blinker" chime, continuous/indefinite —
     * PyQtClusterDemo's duration=-1. */
    assert(HMI_CLUSTER_TELLTALES[3].chime_type == HMI_CHIME_CONTINUOUS);
    assert(HMI_CLUSTER_TELLTALES[3].chime_duration_ms == 0);
    /* 55 (Seatbelt) auto-stops after 90s, per PyQtClusterDemo's duration=90. */
    assert(HMI_CLUSTER_TELLTALES[4].chime_type == HMI_CHIME_CONTINUOUS);
    assert(HMI_CLUSTER_TELLTALES[4].chime_duration_ms == 90000);
    printf("test_telltale_table_matches_reference_ids OK\n");
}

int main(void)
{
    test_resolution_matches_pyqtclusterdemo();
    test_zone_coordinates_match_reference();
    test_gear_cards_use_real_icons_at_real_positions();
    test_gear_icon_dimensions_match_source_pngs();
    test_telltale_table_matches_reference_ids();
    printf("OK\n");
    return 0;
}
