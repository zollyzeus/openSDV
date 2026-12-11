#include "canvas.h"

void hmi_set_pixel(HmiCanvas *c, int x, int y, HmiPixel p)
{
    if ((unsigned)x >= (unsigned)c->width || (unsigned)y >= (unsigned)c->height) return;
    c->pixels[y * c->width + x] = p;
}

void hmi_fill_rect(HmiCanvas *c, int x, int y, int w, int h, HmiPixel p)
{
    int x1 = x < 0 ? 0 : x;
    int y1 = y < 0 ? 0 : y;
    int x2 = (x + w) > c->width  ? c->width  : (x + w);
    int y2 = (y + h) > c->height ? c->height : (y + h);
    for (int j = y1; j < y2; j++) {
        HmiPixel *row = c->pixels + j * c->width;
        for (int i = x1; i < x2; i++)
            row[i] = p;
    }
}

void hmi_fill(HmiCanvas *c, HmiPixel p)
{
    hmi_fill_rect(c, 0, 0, c->width, c->height, p);
}

void hmi_draw_line(HmiCanvas *c, int x0, int y0, int x1, int y1, HmiPixel color)
{
    int dx = x1 - x0, sx = (dx >= 0) ? 1 : -1; dx = (dx >= 0) ? dx : -dx;
    int dy = y1 - y0, sy = (dy >= 0) ? 1 : -1; dy = (dy >= 0) ? dy : -dy;
    int err = dx - dy;
    for (;;) {
        hmi_set_pixel(c, x0, y0, color);
        if (x0 == x1 && y0 == y1) break;
        int e2 = 2 * err;
        if (e2 > -dy) { err -= dy; x0 += sx; }
        if (e2 <  dx) { err += dx; y0 += sy; }
    }
}

void hmi_draw_dot(HmiCanvas *c, int cx, int cy, int r, HmiPixel color)
{
    for (int j = -r; j <= r; j++)
        for (int i = -r; i <= r; i++)
            if (i * i + j * j <= r * r)
                hmi_set_pixel(c, cx + i, cy + j, color);
}
