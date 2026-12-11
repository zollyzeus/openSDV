#include "font_seg7.h"
#include <stdlib.h>  /* abs() */

/*
 * Classic 7-segment encoding — segments a-g:
 *
 *   aaaa
 *  f    b
 *  f    b
 *   gggg
 *  e    c
 *  e    c
 *   dddd  .
 *
 * Bit mask: a=0x40, b=0x20, c=0x10, d=0x08, e=0x04, f=0x02, g=0x01
 */
static const uint8_t s_seg7[12] = {
    /* 0 */ 0x7E,  /* abcdef  */
    /* 1 */ 0x30,  /* bc       */
    /* 2 */ 0x6D,  /* abdeg    */
    /* 3 */ 0x79,  /* abcdg    */
    /* 4 */ 0x33,  /* bcfg     */
    /* 5 */ 0x5B,  /* acdfg    */
    /* 6 */ 0x5F,  /* acdefg   */
    /* 7 */ 0x70,  /* abc      */
    /* 8 */ 0x7F,  /* abcdefg  */
    /* 9 */ 0x7B,  /* abcdfg   */
    /* - */ 0x01,  /* g only   */
    /* ' ' */ 0x00,
};

static uint8_t seg_bits(char ch)
{
    if (ch >= '0' && ch <= '9') return s_seg7[(int)(ch - '0')];
    if (ch == '-') return s_seg7[10];
    return s_seg7[11];  /* blank */
}

/* Draw one segment as a filled (thick-wide) bar, horizontal or vertical. */
static void draw_hseg(HmiCanvas *c, int x, int y, int len, int thick, HmiPixel col)
{
    /* Horizontal segment: bevel the ends by thick/4 for a classic look */
    int bev = thick / 4;
    if (bev < 1) bev = 1;
    hmi_fill_rect(c, x + bev, y, len - 2 * bev, thick, col);
    /* left bevel triangle approximation using thin rectangles */
    for (int i = 0; i < bev; i++) {
        int trim = bev - i;
        hmi_fill_rect(c, x + i, y + trim, 1, thick - 2 * trim, col);
    }
    /* right bevel */
    for (int i = 0; i < bev; i++) {
        int trim = i + 1;
        hmi_fill_rect(c, x + len - 1 - i, y + trim, 1, thick - 2 * trim, col);
    }
}

static void draw_vseg(HmiCanvas *c, int x, int y, int len, int thick, HmiPixel col)
{
    /* Vertical segment */
    int bev = thick / 4;
    if (bev < 1) bev = 1;
    hmi_fill_rect(c, x, y + bev, thick, len - 2 * bev, col);
    for (int i = 0; i < bev; i++) {
        int trim = bev - i;
        hmi_fill_rect(c, x + trim, y + i, thick - 2 * trim, 1, col);
    }
    for (int i = 0; i < bev; i++) {
        int trim = i + 1;
        hmi_fill_rect(c, x + trim, y + len - 1 - i, thick - 2 * trim, 1, col);
    }
}

void hmi_seg7_digit(HmiCanvas *c, int x, int y, int seg_w, int seg_h, int thick,
                    char digit, HmiPixel on_color, HmiPixel off_color)
{
    uint8_t bits = seg_bits(digit);
    int half_h = (seg_h - thick) / 2;  /* length of half-height vertical seg */
    int hseg_len = seg_w;               /* horizontal segment full width */

    /* a — top horizontal */
    draw_hseg(c, x, y, hseg_len, thick, (bits & 0x40) ? on_color : off_color);
    /* b — top-right vertical */
    draw_vseg(c, x + seg_w - thick, y, half_h + thick, thick, (bits & 0x20) ? on_color : off_color);
    /* c — bottom-right vertical */
    draw_vseg(c, x + seg_w - thick, y + half_h, half_h + thick, thick, (bits & 0x10) ? on_color : off_color);
    /* d — bottom horizontal */
    draw_hseg(c, x, y + seg_h - thick, hseg_len, thick, (bits & 0x08) ? on_color : off_color);
    /* e — bottom-left vertical */
    draw_vseg(c, x, y + half_h, half_h + thick, thick, (bits & 0x04) ? on_color : off_color);
    /* f — top-left vertical */
    draw_vseg(c, x, y, half_h + thick, thick, (bits & 0x02) ? on_color : off_color);
    /* g — middle horizontal */
    draw_hseg(c, x, y + half_h, hseg_len, thick, (bits & 0x01) ? on_color : off_color);
}

int hmi_seg7_field_width(int seg_w, int field_digits)
{
    int gap = seg_w / 6;
    if (gap < 2) gap = 2;
    return field_digits * (seg_w + gap) - gap;
}

void hmi_seg7_int(HmiCanvas *c, int x, int y, int seg_w, int seg_h, int thick,
                  int value, int field_digits,
                  HmiPixel on_color, HmiPixel off_color, int dim_lead)
{
    int gap = seg_w / 6;
    if (gap < 2) gap = 2;

    /* Extract digits right-to-left */
    int digits[8] = {0};
    int abs_val = abs(value);
    int neg = (value < 0);
    for (int i = field_digits - 1; i >= 0; i--) {
        digits[i] = abs_val % 10;
        abs_val /= 10;
    }
    int leading = 1;
    for (int i = 0; i < field_digits; i++) {
        int dx = x + i * (seg_w + gap);
        if (i == 0 && neg) {
            hmi_seg7_digit(c, dx, y, seg_w, seg_h, thick, '-', on_color, off_color);
            leading = 0;
        } else {
            int is_lead = leading && (i < field_digits - 1) && (digits[i] == 0);
            char ch = '0' + digits[i];
            HmiPixel fg = on_color;
            if (is_lead) {
                if (!dim_lead) ch = ' ';
                else fg = off_color;  /* dim instead of blank */
            } else {
                leading = 0;
            }
            hmi_seg7_digit(c, dx, y, seg_w, seg_h, thick, ch, fg, off_color);
        }
    }
}

void hmi_seg7_float1(HmiCanvas *c, int x, int y, int seg_w, int seg_h, int thick,
                     float value, int int_digits,
                     HmiPixel on_color, HmiPixel off_color, int dim_lead)
{
    int gap = seg_w / 6;
    if (gap < 2) gap = 2;
    int dot_w = thick + gap;

    /* Integer part */
    int ival = (int)value;
    hmi_seg7_int(c, x, y, seg_w, seg_h, thick, ival, int_digits, on_color, off_color, dim_lead);

    /* Decimal point: a small filled square at the bottom-right of the last int digit */
    int dot_x = x + int_digits * (seg_w + gap) - gap;
    int dot_y = y + seg_h - thick * 2;
    hmi_fill_rect(c, dot_x, dot_y, thick + 2, thick + 2, on_color);

    /* One decimal digit */
    int frac = (int)((value - (float)ival) * 10.0f + 0.5f) % 10;
    if (frac < 0) frac = -frac;
    hmi_seg7_digit(c, dot_x + dot_w, y, seg_w, seg_h, thick, '0' + frac, on_color, off_color);
}
