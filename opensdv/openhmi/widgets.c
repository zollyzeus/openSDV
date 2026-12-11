#include "widgets.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846f
#endif

/* ── Gauge ─────────────────────────────────────────────────────────────── */

void hmi_gauge_init(HmiGauge *g, HmiRingPixel *ring_buf, int ring_capacity,
                     int cx, int cy, int r_out, int r_in, float start_deg, float span_deg)
{
    g->cx = cx; g->cy = cy; g->r_out = r_out; g->r_in = r_in;
    g->start_deg = start_deg; g->span_deg = span_deg;
    g->ring = ring_buf; g->ring_capacity = ring_capacity;
    g->ring_count = 0;

    int r2_out = r_out * r_out, r2_in = r_in * r_in;
    for (int py = cy - r_out - 2; py <= cy + r_out + 2; py++) {
        for (int px = cx - r_out - 2; px <= cx + r_out + 2; px++) {
            int dx = px - cx, dy = py - cy;
            int r2 = dx * dx + dy * dy;
            if (r2 < r2_in || r2 > r2_out) continue;

            float ang = atan2f((float)dy, (float)dx) * 180.0f / M_PI;
            if (ang < 0) ang += 360.0f;
            float phi = ang - start_deg;
            if (phi < 0) phi += 360.0f;
            if (phi > span_deg) continue;

            if (g->ring_count < ring_capacity) {
                g->ring[g->ring_count].x = (int16_t)px;
                g->ring[g->ring_count].y = (int16_t)py;
                g->ring[g->ring_count].phi = phi;
                g->ring_count++;
            }
        }
    }
}

static float hmi_gauge_pct(float value, float min_value, float max_value)
{
    float range = max_value - min_value;
    float pct = range > 0 ? (value - min_value) / range : 0.0f;
    if (pct < 0) pct = 0;
    if (pct > 1) pct = 1;
    return pct;
}

void hmi_gauge_draw_fill(HmiCanvas *c, const HmiGauge *g, float value, float min_value,
                          float max_value, HmiPixel fill_color, HmiPixel track_color)
{
    float fill_deg = hmi_gauge_pct(value, min_value, max_value) * g->span_deg;
    for (int i = 0; i < g->ring_count; i++) {
        HmiPixel col = (g->ring[i].phi <= fill_deg) ? fill_color : track_color;
        hmi_set_pixel(c, g->ring[i].x, g->ring[i].y, col);
    }
}

void hmi_gauge_draw_needle(HmiCanvas *c, const HmiGauge *g, float value, float min_value,
                            float max_value, HmiPixel needle_color, HmiPixel hub_color,
                            HmiPixel hub_center_color)
{
    float pct = hmi_gauge_pct(value, min_value, max_value);
    float ndeg = g->start_deg + pct * g->span_deg;
    float nrad = ndeg * M_PI / 180.0f;
    int tx = g->cx + (int)(cosf(nrad) * (g->r_in - 10));
    int ty = g->cy + (int)(sinf(nrad) * (g->r_in - 10));
    hmi_draw_line(c, g->cx, g->cy, tx, ty, needle_color);
    hmi_draw_dot(c, g->cx, g->cy, 7, hub_color);
    hmi_draw_dot(c, g->cx, g->cy, 3, hub_center_color);
}

void hmi_gauge_draw_marker(HmiCanvas *c, const HmiGauge *g, float value, float min_value,
                            float max_value, int radius_margin, int dot_radius, HmiPixel color)
{
    float pct = hmi_gauge_pct(value, min_value, max_value);
    float deg = g->start_deg + pct * g->span_deg;
    float rad = deg * M_PI / 180.0f;
    int mx = g->cx + (int)(cosf(rad) * (g->r_out + radius_margin));
    int my = g->cy + (int)(sinf(rad) * (g->r_out + radius_margin));
    hmi_draw_dot(c, mx, my, dot_radius, color);
}

void hmi_gauge_draw_ticks(HmiCanvas *c, const HmiGauge *g, float min_value, float max_value,
                           float major_step, float minor_step, HmiPixel major_color,
                           HmiPixel minor_color, int major_label_scale)
{
    float range = max_value - min_value;
    if (range <= 0 || minor_step <= 0) return;
    for (float v = min_value; v <= max_value + 1e-3f; v += minor_step) {
        float pct = (v - min_value) / range;
        float a = g->start_deg + pct * g->span_deg;
        float rad = a * M_PI / 180.0f;
        int is_major = fmodf(v - min_value, major_step) < 1e-3f ||
                       fmodf(major_step - fmodf(v - min_value, major_step), major_step) < 1e-3f;
        int len = is_major ? 14 : 5;
        int ro = g->r_out - 6, ri = ro - len;
        int x0 = g->cx + (int)(cosf(rad) * ro), y0 = g->cy + (int)(sinf(rad) * ro);
        int x1 = g->cx + (int)(cosf(rad) * ri), y1 = g->cy + (int)(sinf(rad) * ri);
        hmi_draw_line(c, x0, y0, x1, y1, is_major ? major_color : minor_color);

        if (is_major && major_label_scale > 0) {
            char buf[12];
            snprintf(buf, sizeof(buf), "%d", (int)(v + 0.5f));
            int lr = g->r_out - 32;
            int lx = g->cx + (int)(cosf(rad) * lr), ly = g->cy + (int)(sinf(rad) * lr);
            int w = hmi_text_width(buf, major_label_scale);
            hmi_draw_string(c, lx - w / 2, ly - 4 * major_label_scale, buf, minor_color,
                             major_label_scale);
        }
    }
}

/* ── Lamp ──────────────────────────────────────────────────────────────── */

void hmi_lamp_draw(HmiCanvas *c, int x, int y, int w, int h, const char *label,
                    int on, HmiPixel on_color, HmiPixel off_color,
                    HmiPixel on_text_color, HmiPixel off_text_color)
{
    hmi_fill_rect(c, x, y, w, h, on ? on_color : off_color);
    hmi_draw_string(c, x + (w - hmi_text_width(label, 1)) / 2, y + (h - 8) / 2, label,
                     on ? on_text_color : off_text_color, 1);
}

/* ── Bar ───────────────────────────────────────────────────────────────── */

void hmi_bar_draw(HmiCanvas *c, int x, int y, int w, int h, float value, float min_value,
                   float max_value, HmiPixel fill_color, HmiPixel track_color)
{
    hmi_fill_rect(c, x, y, w, h, track_color);
    float range = max_value - min_value;
    float pct = range > 0 ? (value - min_value) / range : 0.0f;
    if (pct < 0) pct = 0;
    if (pct > 1) pct = 1;
    hmi_fill_rect(c, x, y, (int)(w * pct), h, fill_color);
}

void hmi_bar_draw_bipolar(HmiCanvas *c, int x, int y, int w, int h, float value, float max_abs,
                           HmiPixel pos_color, HmiPixel neg_color, HmiPixel track_color,
                           HmiPixel center_color)
{
    hmi_fill_rect(c, x, y, w, h, track_color);
    int mid = x + w / 2;
    float v = value < -max_abs ? -max_abs : (value > max_abs ? max_abs : value);
    int half = w / 2;
    int fw = max_abs > 0 ? (int)(fabsf(v) / max_abs * half) : 0;
    if (v >= 0) hmi_fill_rect(c, mid, y, fw, h, pos_color);
    else        hmi_fill_rect(c, mid - fw, y, fw, h, neg_color);
    hmi_fill_rect(c, mid - 1, y - 2, 2, h + 4, center_color);
}

/* ── Panel frame ───────────────────────────────────────────────────────── */

void hmi_panel_frame(HmiCanvas *c, int x, int y, int w, int h, const char *title,
                      HmiPixel panel_color, HmiPixel border_color, HmiPixel title_color)
{
    hmi_fill_rect(c, x, y, w, h, panel_color);
    hmi_fill_rect(c, x, y, w, 2, border_color);
    hmi_fill_rect(c, x, y + h - 2, w, 2, border_color);
    hmi_fill_rect(c, x, y, 2, h, border_color);
    hmi_fill_rect(c, x + w - 2, y, 2, h, border_color);
    if (title) {
        hmi_draw_string(c, x + 10, y + 8, title, title_color, 1);
        hmi_fill_rect(c, x + 10, y + 20, w - 20, 1, border_color);
    }
}

/* ── Trace log ─────────────────────────────────────────────────────────── */

void hmi_tracelog_init(HmiTraceLog *log, char lines[][HMI_TRACELOG_LINE_LEN], int capacity)
{
    log->lines = lines;
    log->capacity = capacity;
    log->count = 0;
    log->head = 0;
}

void hmi_tracelog_push(HmiTraceLog *log, const char *text)
{
    int write_idx = (log->head + log->count) % log->capacity;
    if (log->count == log->capacity) {
        write_idx = log->head;
        log->head = (log->head + 1) % log->capacity;
    } else {
        log->count++;
    }
    int i = 0;
    for (; i < HMI_TRACELOG_LINE_LEN - 1 && text[i]; i++)
        log->lines[write_idx][i] = text[i];
    log->lines[write_idx][i] = '\0';
}

void hmi_tracelog_draw(HmiCanvas *c, const HmiTraceLog *log, int x, int y, int line_h,
                        int scale, HmiPixel color)
{
    for (int i = 0; i < log->count; i++) {
        int idx = (log->head + i) % log->capacity;
        hmi_draw_string(c, x, y + i * line_h, log->lines[idx], color, scale);
    }
}
