/* hu_core — portable head-unit logic: SOME/IP event codec, state, button actions, layout, software renderer.
 * No QNX or OS dependency, so it is unit-tested on the host and linked unchanged into the QNX app.
 *
 * Wire format = tools/hvac_hub.py: SOME/IP service 0x0007 NOTIFICATION, one payload byte.
 *   TEMP 0x8010 (16..30)   AC 0x8011 (0/1)   FAN 0x8012 (0..5)         both directions
 *   CC_CMD 0x8013 (1 SET, 2 RESUME, 3 CANCEL, 4 +5, 5 -5)               head unit -> hub
 *   CC_SPD 0x8014, CC_STATE 0x8015 (0 off, 1 active)                    hub -> head unit
 *   SYNC 0x8000 (value 0)                                               head unit -> hub: "publish your state"
 */
#ifndef HU_CORE_H
#define HU_CORE_H
#include <stdint.h>

#define HU_SVC       0x0007
#define HU_EV_SYNC   0x8000
#define HU_EV_TEMP   0x8010
#define HU_EV_AC     0x8011
#define HU_EV_FAN    0x8012
#define HU_EV_CC_CMD 0x8013
#define HU_EV_CC_SPD 0x8014
#define HU_EV_CC_STATE 0x8015
#define HU_PKT_LEN   17
#define HU_TEMP_MIN 16
#define HU_TEMP_MAX 30
#define HU_FAN_MAX   5

#define HU_DESIGN_W 1280
#define HU_DESIGN_H 720

enum { HU_BTN_NONE = -1, HU_BTN_TEMP_DN, HU_BTN_TEMP_UP, HU_BTN_AC, HU_BTN_FAN_DN, HU_BTN_FAN_UP,
       HU_BTN_CC_DEC, HU_BTN_CC_SET, HU_BTN_CC_RES, HU_BTN_CC_CANCEL, HU_BTN_CC_INC, HU_BTN_COUNT };

typedef struct {
    int temp, ac, fan;          /* climate, as last published by the hub */
    int cc_state, cc_set;       /* cruise control: 0 off / 1 active, set speed km/h */
    int have_climate, have_cc;  /* 0 until the hub has told us */
    double last_rx_s;           /* monotonic time of the last accepted packet, 0 = never */
} hu_state_t;

typedef struct { int x, y, w, h; const char *label; } hu_btn_t;
extern const hu_btn_t HU_BUTTONS[HU_BTN_COUNT];   /* design coordinates (1280x720) */

int  hu_build_event(uint8_t out[HU_PKT_LEN], uint16_t event, uint8_t value, uint16_t session);
int  hu_parse_event(const uint8_t *p, int n, uint16_t *event, uint8_t *value);   /* 1 = valid notification of svc 7 */
int  hu_apply_event(hu_state_t *s, uint16_t event, uint8_t value, double now_s); /* 1 = state changed */
int  hu_button_action(int btn, const hu_state_t *s, uint16_t *event, uint8_t *value); /* 1 = send this event */
int  hu_hit_test(int x, int y, int W, int H);                                    /* physical px -> button or NONE */
void hu_render(uint32_t *px, int stride_px, int W, int H, const hu_state_t *s, int pressed_btn,
               int cursor_x, int cursor_y, int swap_rb, const char *hub_label, double now_s);
/* hu_render = hu_render_scene + hu_draw_cursor. The split lets a pointer move redraw only the cursor's rectangle. */
void hu_render_scene(uint32_t *px, int stride_px, int W, int H, const hu_state_t *s, int pressed_btn,
                     int swap_rb, const char *hub_label, double now_s);
void hu_draw_cursor(uint32_t *px, int stride_px, int W, int H, int cursor_x, int cursor_y, int swap_rb);
void hu_cursor_rect(int cursor_x, int cursor_y, int *x, int *y, int *w, int *h);
#endif
