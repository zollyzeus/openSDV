#pragma once
#include "canvas.h"

/*
 * Fixed-size RGB565 bitmap icons — the same technique text.c's font glyphs use (a flat
 * compile-time pixel array, no filesystem, no decoder), generalized to arbitrary width/height
 * so real icon art (e.g. the tell-tale icon set PyQtClusterDemo ships, credited in its README to
 * a Figma community file) can be embedded as C data. See tools/png_to_hmi_bitmap.py for the
 * offline PNG -> C array converter.
 */
typedef struct {
    int width, height;
    const HmiPixel *pixels;   /* row-major, width*height entries */
    int has_transparent_key;
    HmiPixel transparent_key; /* pixels equal to this are skipped (not drawn) when set */
} HmiBitmap;

void hmi_draw_bitmap(HmiCanvas *c, int x, int y, const HmiBitmap *bmp);

/* Alpha-blend bitmap onto canvas: 0=transparent, 255=opaque. */
void hmi_draw_bitmap_alpha(HmiCanvas *c, int x, int y, const HmiBitmap *bmp, uint8_t alpha);
