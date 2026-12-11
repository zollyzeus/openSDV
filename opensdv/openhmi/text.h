#pragma once
#include "canvas.h"

/* Degree symbol ('\xB0' / Latin-1 0xB0 is out of font8x8's ASCII 32-127
 * range and silently falls back to '?' in hmi_draw_char) — use this
 * sentinel character in place of a literal "\xB0" to draw a real small
 * ring glyph instead. Picked from the C0 control range, so it can never
 * collide with a real printable character in a format string. */
#define HMI_DEGREE_CHAR '\x01'

void hmi_draw_char(HmiCanvas *c, int x, int y, char ch, HmiPixel fg, int scale);
void hmi_draw_string(HmiCanvas *c, int x, int y, const char *s, HmiPixel fg, int scale);

/* Width in pixels of `s` drawn at the given scale — for right-aligning or centering text. */
int hmi_text_width(const char *s, int scale);

/* Draw `s` centered horizontally around cx. */
void hmi_draw_string_centered(HmiCanvas *c, int cx, int y, const char *s, HmiPixel fg, int scale);

/* Draw `s` with a one-pixel drop shadow (shadow drawn first at x+1,y+1 in shadow_color). */
void hmi_draw_string_shadow(HmiCanvas *c, int x, int y, const char *s,
                             HmiPixel fg, HmiPixel shadow_color, int scale);
