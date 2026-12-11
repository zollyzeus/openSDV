#pragma once
#include "canvas.h"
#include "text.h"

/* ── Gauge: a radial dial filled by value, with optional needle/marker/ticks ──
 *
 * The ring-pixel precompute (hmi_gauge_init) avoids calling atan2f per pixel on every frame —
 * on an FPU-less core like the ARM926 this project targets, that was the dominant cost of a
 * redraw. Call it once at startup; hmi_gauge_draw() then just scans the precomputed array.
 * The ring buffer is caller-owned so more than one gauge can exist on screen at once, each with
 * its own buffer and geometry. */
typedef struct { int16_t x, y; float phi; } HmiRingPixel;

typedef struct {
    int cx, cy, r_out, r_in;
    float start_deg, span_deg;
    HmiRingPixel *ring;
    int ring_capacity;
    int ring_count;
} HmiGauge;

void hmi_gauge_init(HmiGauge *g, HmiRingPixel *ring_buf, int ring_capacity,
                     int cx, int cy, int r_out, int r_in, float start_deg, float span_deg);
void hmi_gauge_draw_fill(HmiCanvas *c, const HmiGauge *g, float value, float min_value,
                          float max_value, HmiPixel fill_color, HmiPixel track_color);
void hmi_gauge_draw_needle(HmiCanvas *c, const HmiGauge *g, float value, float min_value,
                            float max_value, HmiPixel needle_color, HmiPixel hub_color,
                            HmiPixel hub_center_color);
void hmi_gauge_draw_marker(HmiCanvas *c, const HmiGauge *g, float value, float min_value,
                            float max_value, int radius_margin, int dot_radius, HmiPixel color);
void hmi_gauge_draw_ticks(HmiCanvas *c, const HmiGauge *g, float min_value, float max_value,
                           float major_step, float minor_step, HmiPixel major_color,
                           HmiPixel minor_color, int major_label_scale);

/* ── Lamp: a filled rectangle that switches color/label when on/off ── */
void hmi_lamp_draw(HmiCanvas *c, int x, int y, int w, int h, const char *label,
                    int on, HmiPixel on_color, HmiPixel off_color,
                    HmiPixel on_text_color, HmiPixel off_text_color);

/* ── Bar: a proportional fill, unipolar (0..max) or bipolar (-max..+max around center) ── */
void hmi_bar_draw(HmiCanvas *c, int x, int y, int w, int h, float value, float min_value,
                   float max_value, HmiPixel fill_color, HmiPixel track_color);
void hmi_bar_draw_bipolar(HmiCanvas *c, int x, int y, int w, int h, float value, float max_abs,
                           HmiPixel pos_color, HmiPixel neg_color, HmiPixel track_color,
                           HmiPixel center_color);

/* ── Panel: a bordered, titled box — the common frame other widgets sit inside ── */
void hmi_panel_frame(HmiCanvas *c, int x, int y, int w, int h, const char *title,
                      HmiPixel panel_color, HmiPixel border_color, HmiPixel title_color);

/* ── Trace log: a fixed-capacity scrolling text ring buffer ──
 * The line buffer is caller-owned: `char lines[N][HMI_TRACELOG_LINE_LEN]`. */
#define HMI_TRACELOG_LINE_LEN 48

typedef struct {
    char (*lines)[HMI_TRACELOG_LINE_LEN];
    int capacity;
    int count;   /* valid lines, <= capacity */
    int head;    /* ring index of the oldest valid line */
} HmiTraceLog;

void hmi_tracelog_init(HmiTraceLog *log, char lines[][HMI_TRACELOG_LINE_LEN], int capacity);
void hmi_tracelog_push(HmiTraceLog *log, const char *text);
void hmi_tracelog_draw(HmiCanvas *c, const HmiTraceLog *log, int x, int y, int line_h,
                        int scale, HmiPixel color);
