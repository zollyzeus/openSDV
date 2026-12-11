#include "bitmap.h"
#include <stdint.h>

void hmi_draw_bitmap(HmiCanvas *c, int x, int y, const HmiBitmap *bmp)
{
    for (int row = 0; row < bmp->height; row++) {
        for (int col = 0; col < bmp->width; col++) {
            HmiPixel p = bmp->pixels[row * bmp->width + col];
            if (bmp->has_transparent_key && p == bmp->transparent_key)
                continue;
            hmi_set_pixel(c, x + col, y + row, p);
        }
    }
}

void hmi_draw_bitmap_alpha(HmiCanvas *c, int x, int y, const HmiBitmap *bmp, uint8_t alpha)
{
    if (alpha == 0) return;
    if (alpha == 255) { hmi_draw_bitmap(c, x, y, bmp); return; }

    for (int row = 0; row < bmp->height; row++) {
        for (int col = 0; col < bmp->width; col++) {
            HmiPixel src = bmp->pixels[row * bmp->width + col];
            if (bmp->has_transparent_key && src == bmp->transparent_key)
                continue;
            int px = x + col, py = y + row;
            if (px < 0 || px >= c->width || py < 0 || py >= c->height) continue;
            HmiPixel dst = c->pixels[py * c->width + px];

            uint32_t sr = (src >> 16) & 0xFF;
            uint32_t sg = (src >>  8) & 0xFF;
            uint32_t sb =  src        & 0xFF;
            uint32_t dr = (dst >> 16) & 0xFF;
            uint32_t dg = (dst >>  8) & 0xFF;
            uint32_t db =  dst        & 0xFF;
            uint32_t ia = 255 - alpha;
            uint32_t r = (sr * alpha + dr * ia) / 255;
            uint32_t g = (sg * alpha + dg * ia) / 255;
            uint32_t b = (sb * alpha + db * ia) / 255;
            c->pixels[py * c->width + px] = (r << 16) | (g << 8) | b;
        }
    }
}
