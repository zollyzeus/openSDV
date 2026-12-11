#include "text.h"
#include "font8x8.h"
#include <string.h>

/* Small ring, sitting in the upper-left of the 8x8 cell like a real
 * superscript degree mark — not part of font8x8[] itself (see
 * HMI_DEGREE_CHAR's comment in text.h for why). */
static const uint8_t degree_glyph[8] = {
    0x00, 0x38, 0x44, 0x44, 0x38, 0x00, 0x00, 0x00,
};

void hmi_draw_char(HmiCanvas *c, int x, int y, char ch, HmiPixel fg, int scale)
{
    unsigned char uch = (unsigned char)ch;
    const uint8_t *glyph;
    if (uch == (unsigned char)HMI_DEGREE_CHAR) {
        glyph = degree_glyph;
    } else {
        if (uch < 32 || uch > 127) uch = '?';
        glyph = font8x8[(int)uch - 32];
    }
    for (int row = 0; row < 8; row++) {
        uint8_t bits = glyph[row];
        for (int col = 0; col < 8; col++) {
            if (bits & (0x01 << col)) {
                if (scale == 1)
                    hmi_set_pixel(c, x + col, y + row, fg);
                else
                    hmi_fill_rect(c, x + col * scale, y + row * scale, scale, scale, fg);
            }
        }
    }
}

void hmi_draw_string(HmiCanvas *c, int x, int y, const char *s, HmiPixel fg, int scale)
{
    int cx = x;
    while (*s) {
        hmi_draw_char(c, cx, y, *s, fg, scale);
        cx += 8 * scale;
        s++;
    }
}

int hmi_text_width(const char *s, int scale)
{
    return (int)strlen(s) * 8 * scale;
}

void hmi_draw_string_centered(HmiCanvas *c, int cx, int y, const char *s, HmiPixel fg, int scale)
{
    int w = hmi_text_width(s, scale);
    hmi_draw_string(c, cx - w / 2, y, s, fg, scale);
}

void hmi_draw_string_shadow(HmiCanvas *c, int x, int y, const char *s,
                             HmiPixel fg, HmiPixel shadow_color, int scale)
{
    hmi_draw_string(c, x + scale, y + scale, s, shadow_color, scale);
    hmi_draw_string(c, x, y, s, fg, scale);
}
