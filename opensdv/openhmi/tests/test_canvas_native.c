/*
 * Native (host-compiled) tests for openhmi's portable logic: canvas.c, text.c, widgets.c have no
 * architecture-specific code (no MMIO registers), so they compile and run directly on the host
 * with plain gcc, independent of the arm-none-eabi toolchain or QEMU — a fast, exact way to
 * verify pixel-level behavior. backend_pl110.c, backend_ram.c and audio.c are hardware-specific
 * and are verified separately by booting real QEMU binaries (see
 * use_cases/cruise_control/09_vecu/{ic_display,cc_vecu}).
 *
 * Run via: gcc -I.. -o test_canvas_native test_canvas_native.c ../canvas.c ../text.c ../widgets.c -lm
 *          ./test_canvas_native   (exits 0 and prints "OK" iff every check passes)
 */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "canvas.h"
#include "text.h"
#include "widgets.h"

#define W 64
#define H 64

static HmiCanvas make_canvas(HmiPixel *buf)
{
    HmiCanvas c = { W, H, buf };
    return c;
}

static void test_fill_and_pixel(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, HMI_COL_BG);
    for (int i = 0; i < W * H; i++) assert(buf[i] == HMI_COL_BG);

    hmi_set_pixel(&c, 5, 5, HMI_COL_WHITE);
    assert(buf[5 * W + 5] == HMI_COL_WHITE);

    /* out of bounds must not crash or write anywhere in-bounds */
    hmi_set_pixel(&c, -1, 0, HMI_COL_WHITE);
    hmi_set_pixel(&c, W, 0, HMI_COL_WHITE);
    hmi_set_pixel(&c, 0, H, HMI_COL_WHITE);
    printf("test_fill_and_pixel OK\n");
}

static void test_fill_rect_clips_to_canvas(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_fill_rect(&c, -5, -5, 20, 20, HMI_COL_WHITE);
    /* top-left 15x15 should be filled (clipped from -5..15) */
    assert(buf[0] == HMI_COL_WHITE);
    assert(buf[14 * W + 14] == HMI_COL_WHITE);
    assert(buf[16 * W + 16] == 0);

    hmi_fill_rect(&c, W - 5, H - 5, 20, 20, HMI_COL_WHITE);
    assert(buf[(H - 1) * W + (W - 1)] == HMI_COL_WHITE);
    printf("test_fill_rect_clips_to_canvas OK\n");
}

static void test_draw_line_endpoints(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_draw_line(&c, 2, 2, 10, 2, HMI_COL_WHITE);
    assert(buf[2 * W + 2] == HMI_COL_WHITE);
    assert(buf[2 * W + 10] == HMI_COL_WHITE);
    for (int x = 2; x <= 10; x++) assert(buf[2 * W + x] == HMI_COL_WHITE);
    printf("test_draw_line_endpoints OK\n");
}

static void test_draw_dot_radius(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_draw_dot(&c, 20, 20, 3, HMI_COL_WHITE);
    assert(buf[20 * W + 20] == HMI_COL_WHITE);       /* center */
    assert(buf[20 * W + 23] == HMI_COL_WHITE);       /* on the radius */
    assert(buf[20 * W + 25] == 0);                   /* outside */
    printf("test_draw_dot_radius OK\n");
}

static void test_text_width_and_draw(void)
{
    assert(hmi_text_width("AB", 1) == 16);
    assert(hmi_text_width("AB", 2) == 32);

    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_draw_string(&c, 0, 0, "A", HMI_COL_WHITE, 1);
    int any_set = 0;
    for (int i = 0; i < 64; i++) if (buf[i] == HMI_COL_WHITE) any_set = 1;
    assert(any_set);
    printf("test_text_width_and_draw OK\n");
}

static void test_gauge_fill_tracks_value(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    HmiRingPixel ring[2000];
    HmiGauge g;
    hmi_gauge_init(&g, ring, 2000, 32, 32, 25, 18, 120.0f, 300.0f);
    assert(g.ring_count > 0);

    hmi_fill(&c, 0);
    hmi_gauge_draw_fill(&c, &g, 0.0f, 0.0f, 200.0f, HMI_COL_ACTIVE, HMI_COL_TRACK);
    int fill_at_zero = 0;
    for (int i = 0; i < g.ring_count; i++)
        if (buf[g.ring[i].y * W + g.ring[i].x] == HMI_COL_ACTIVE) fill_at_zero++;
    assert(fill_at_zero == 0);  /* value==min: nothing filled */

    hmi_fill(&c, 0);
    hmi_gauge_draw_fill(&c, &g, 200.0f, 0.0f, 200.0f, HMI_COL_ACTIVE, HMI_COL_TRACK);
    int fill_at_max = 0;
    for (int i = 0; i < g.ring_count; i++)
        if (buf[g.ring[i].y * W + g.ring[i].x] == HMI_COL_ACTIVE) fill_at_max++;
    assert(fill_at_max == g.ring_count);  /* value==max: everything filled */
    printf("test_gauge_fill_tracks_value OK\n");
}

static void test_lamp_switches_color(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_lamp_draw(&c, 0, 0, 20, 10, "X", 1, HMI_COL_WARN, HMI_COL_TRACK, HMI_COL_WHITE, HMI_COL_GREY);
    assert(buf[0] == HMI_COL_WARN);

    hmi_fill(&c, 0);
    hmi_lamp_draw(&c, 0, 0, 20, 10, "X", 0, HMI_COL_WARN, HMI_COL_TRACK, HMI_COL_WHITE, HMI_COL_GREY);
    assert(buf[0] == HMI_COL_TRACK);
    printf("test_lamp_switches_color OK\n");
}

static void test_bar_proportional_fill(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_bar_draw(&c, 0, 0, 40, 4, 50.0f, 0.0f, 100.0f, HMI_COL_ACTIVE, HMI_COL_TRACK);
    assert(buf[0] == HMI_COL_ACTIVE);       /* filled half */
    assert(buf[19] == HMI_COL_ACTIVE);
    assert(buf[21] == HMI_COL_TRACK);       /* unfilled half */
}

static void test_bar_bipolar_sign(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_bar_draw_bipolar(&c, 0, 0, 40, 4, 50.0f, 100.0f, HMI_COL_ACTIVE, HMI_COL_WARN, HMI_COL_TRACK, HMI_COL_WHITE);
    assert(buf[25] == HMI_COL_ACTIVE);      /* positive value fills to the right of center */

    hmi_fill(&c, 0);
    hmi_bar_draw_bipolar(&c, 0, 0, 40, 4, -50.0f, 100.0f, HMI_COL_ACTIVE, HMI_COL_WARN, HMI_COL_TRACK, HMI_COL_WHITE);
    assert(buf[15] == HMI_COL_WARN);        /* negative value fills to the left of center */
    printf("test_bar OK\n");
}

static void test_tracelog_ring_behavior(void)
{
    char lines[3][HMI_TRACELOG_LINE_LEN];
    HmiTraceLog log;
    hmi_tracelog_init(&log, lines, 3);
    hmi_tracelog_push(&log, "one");
    hmi_tracelog_push(&log, "two");
    assert(log.count == 2);
    assert(strcmp(log.lines[log.head], "one") == 0);

    hmi_tracelog_push(&log, "three");
    hmi_tracelog_push(&log, "four");  /* overflows capacity 3: "one" must be evicted */
    assert(log.count == 3);
    assert(strcmp(log.lines[log.head], "two") == 0);
    printf("test_tracelog_ring_behavior OK\n");
}

static void test_panel_frame_draws_border(void)
{
    HmiPixel buf[W * H];
    HmiCanvas c = make_canvas(buf);
    hmi_fill(&c, 0);
    hmi_panel_frame(&c, 0, 0, 20, 20, "T", HMI_COL_PANEL, HMI_COL_BORDER, HMI_COL_TITLE);
    assert(buf[0] == HMI_COL_BORDER);           /* top border */
    assert(buf[5 * W + 0] == HMI_COL_BORDER);   /* left border */
    assert(buf[5 * W + 10] == HMI_COL_PANEL);   /* interior */
    printf("test_panel_frame_draws_border OK\n");
}

int main(void)
{
    test_fill_and_pixel();
    test_fill_rect_clips_to_canvas();
    test_draw_line_endpoints();
    test_draw_dot_radius();
    test_text_width_and_draw();
    test_gauge_fill_tracks_value();
    test_lamp_switches_color();
    test_bar_proportional_fill();
    test_bar_bipolar_sign();
    test_tracelog_ring_behavior();
    test_panel_frame_draws_border();
    printf("OK\n");
    return 0;
}
