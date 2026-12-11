/* Host unit test for hu_core. Prints the encoded packet for a few events so the Python test can compare it
 * byte for byte with tools/hvac_hub.py::build_event. Exit 0 = all checks passed. */
#include <stdio.h>
#include <string.h>
#include "hu_core.h"

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

int main(int argc, char **argv)
{
    if (argc > 1 && !strcmp(argv[1], "--dump")) {          /* event value session -> hex */
        uint8_t p[HU_PKT_LEN]; hu_build_event(p, 0x8013, 4, 0x0102);
        for (int i = 0; i < HU_PKT_LEN; i++) printf("%02x", p[i]);
        printf("\n");
        return 0;
    }
    uint8_t p[HU_PKT_LEN]; uint16_t ev; uint8_t v;
    hu_build_event(p, HU_EV_TEMP, 23, 7);
    CHECK(hu_parse_event(p, HU_PKT_LEN, &ev, &v) && ev == HU_EV_TEMP && v == 23);
    p[14] = 0x00; CHECK(!hu_parse_event(p, HU_PKT_LEN, &ev, &v));            /* not a notification */
    hu_build_event(p, HU_EV_TEMP, 23, 7); p[1] = 0x08; CHECK(!hu_parse_event(p, HU_PKT_LEN, &ev, &v)); /* other service */
    CHECK(!hu_parse_event(p, 10, &ev, &v));                                    /* truncated */

    hu_state_t s; memset(&s, 0, sizeof s);
    CHECK(hu_apply_event(&s, HU_EV_TEMP, 24, 1.0) && s.temp == 24 && s.have_climate && s.last_rx_s == 1.0);
    CHECK(!hu_apply_event(&s, HU_EV_TEMP, 24, 2.0));                            /* same value: no change */
    CHECK(!hu_apply_event(&s, HU_EV_TEMP, 99, 3.0) && s.temp == 24);            /* out of range ignored */
    CHECK(hu_apply_event(&s, HU_EV_AC, 3, 4.0) && s.ac == 1);                   /* bit 0 only */
    CHECK(hu_apply_event(&s, HU_EV_FAN, 9, 5.0) && s.fan == HU_FAN_MAX);        /* clamped */
    CHECK(hu_apply_event(&s, HU_EV_CC_STATE, 1, 6.0) && s.cc_state == 1 && s.have_cc);
    CHECK(hu_apply_event(&s, HU_EV_CC_SPD, 80, 7.0) && s.cc_set == 80);
    CHECK(!hu_apply_event(&s, HU_EV_CC_CMD, 1, 8.0));                           /* commands are not state */

    /* button actions: limits and toggles */
    s.temp = HU_TEMP_MAX; CHECK(hu_button_action(HU_BTN_TEMP_UP, &s, &ev, &v) && ev == HU_EV_TEMP && v == HU_TEMP_MAX);
    s.temp = HU_TEMP_MIN; CHECK(hu_button_action(HU_BTN_TEMP_DN, &s, &ev, &v) && v == HU_TEMP_MIN);
    s.temp = 22;          CHECK(hu_button_action(HU_BTN_TEMP_UP, &s, &ev, &v) && v == 23);
    s.ac = 1;             CHECK(hu_button_action(HU_BTN_AC, &s, &ev, &v) && ev == HU_EV_AC && v == 0);
    s.fan = 0;            CHECK(hu_button_action(HU_BTN_FAN_DN, &s, &ev, &v) && v == 0);
    s.fan = HU_FAN_MAX;   CHECK(hu_button_action(HU_BTN_FAN_UP, &s, &ev, &v) && v == HU_FAN_MAX);
    CHECK(hu_button_action(HU_BTN_CC_SET, &s, &ev, &v) && ev == HU_EV_CC_CMD && v == 1);
    CHECK(hu_button_action(HU_BTN_CC_RES, &s, &ev, &v) && v == 2);
    CHECK(hu_button_action(HU_BTN_CC_CANCEL, &s, &ev, &v) && v == 3);
    CHECK(hu_button_action(HU_BTN_CC_INC, &s, &ev, &v) && v == 4);
    CHECK(hu_button_action(HU_BTN_CC_DEC, &s, &ev, &v) && v == 5);
    CHECK(!hu_button_action(HU_BTN_NONE, &s, &ev, &v));
    hu_state_t blank; memset(&blank, 0, sizeof blank);                          /* unknown state: assume 22 C, fan 0 */
    CHECK(hu_button_action(HU_BTN_TEMP_UP, &blank, &ev, &v) && v == 23);

    /* hit testing at several window sizes: every button's centre hits itself, the card gap hits nothing */
    static const int sizes[][2] = { {1280, 720}, {1920, 1080}, {1024, 600}, {800, 480}, {1920, 720} };
    for (unsigned k = 0; k < sizeof sizes / sizeof sizes[0]; k++) {
        int W = sizes[k][0], H = sizes[k][1];
        float sx = (float)W / HU_DESIGN_W, sy = (float)H / HU_DESIGN_H, sc = sx < sy ? sx : sy;
        int ox = (int)((W - HU_DESIGN_W * sc) / 2), oy = (int)((H - HU_DESIGN_H * sc) / 2);
        for (int b = 0; b < HU_BTN_COUNT; b++) {
            int cx = ox + (int)((HU_BUTTONS[b].x + HU_BUTTONS[b].w / 2) * sc);
            int cy = oy + (int)((HU_BUTTONS[b].y + HU_BUTTONS[b].h / 2) * sc);
            CHECK(hu_hit_test(cx, cy, W, H) == b);
        }
        CHECK(hu_hit_test(ox + (int)(630 * sc), oy + (int)(400 * sc), W, H) == HU_BTN_NONE);  /* between the cards */
    }

    /* buttons must not overlap each other */
    for (int a = 0; a < HU_BTN_COUNT; a++)
        for (int b = a + 1; b < HU_BTN_COUNT; b++) {
            const hu_btn_t *A = &HU_BUTTONS[a], *B = &HU_BUTTONS[b];
            CHECK(A->x + A->w <= B->x || B->x + B->w <= A->x || A->y + A->h <= B->y || B->y + B->h <= A->y);
        }

    printf(fails ? "hu_core_test: %d FAILED\n" : "hu_core_test: all checks passed\n", fails);
    return fails ? 1 : 0;
}
