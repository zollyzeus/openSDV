/* QNX Screen backend: one full-screen window, double buffered, pointer events from the Screen event queue. */
#include "hu_backend.h"
#include <screen/screen.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static screen_context_t ctx;
static screen_window_t win;
static screen_event_t ev;
static screen_buffer_t bufs[2];
static int cur, size[2];

int hu_backend_open(int *w, int *h)
{
    if (screen_create_context(&ctx, SCREEN_APPLICATION_CONTEXT)) { perror("screen_create_context"); return -1; }
    if (screen_create_window(&win, ctx)) { perror("screen_create_window"); return -1; }
    int fmt = SCREEN_FORMAT_RGBX8888, usage = SCREEN_USAGE_WRITE | SCREEN_USAGE_NATIVE;
    screen_set_window_property_iv(win, SCREEN_PROPERTY_FORMAT, &fmt);
    screen_set_window_property_iv(win, SCREEN_PROPERTY_USAGE, &usage);
    if (screen_create_window_buffers(win, 2)) { perror("screen_create_window_buffers"); return -1; }
    screen_get_window_property_iv(win, SCREEN_PROPERTY_BUFFER_SIZE, size);
    screen_get_window_property_pv(win, SCREEN_PROPERTY_RENDER_BUFFERS, (void **)bufs);
    if (screen_create_event(&ev)) { perror("screen_create_event"); return -1; }
    *w = size[0]; *h = size[1];
    fprintf(stderr, "qnx_hu: Screen window %dx%d\n", size[0], size[1]);
    return 0;
}

uint32_t *hu_backend_buffer(int *stride)
{
    void *p = NULL; int st = 0;
    screen_get_buffer_property_pv(bufs[cur], SCREEN_PROPERTY_POINTER, &p);
    screen_get_buffer_property_iv(bufs[cur], SCREEN_PROPERTY_STRIDE, &st);
    *stride = st / 4;
    return (uint32_t *)p;
}

void hu_backend_present(void)
{
    int dirty[4] = { 0, 0, size[0], size[1] };
    screen_post_window(win, bufs[cur], 1, dirty, 0);
    cur ^= 1;
}

hu_input_t hu_backend_poll(int timeout_ms)
{
    hu_input_t in = {0, 0, 0, 0};
    if (screen_get_event(ctx, ev, (uint64_t)timeout_ms * 1000000ull) != 0) return in;
    int type = 0;
    screen_get_event_property_iv(ev, SCREEN_PROPERTY_TYPE, &type);
    if (type == SCREEN_EVENT_CLOSE) { in.kind = 2; return in; }
    if (type == SCREEN_EVENT_POINTER) {
        int pos[2] = {0, 0}, btn = 0;
        screen_get_event_property_iv(ev, SCREEN_PROPERTY_POSITION, pos);
        screen_get_event_property_iv(ev, SCREEN_PROPERTY_BUTTONS, &btn);
        in.kind = 1; in.x = pos[0]; in.y = pos[1]; in.buttons = btn & 1;   /* left button only */
    }
    return in;
}

void hu_backend_close(void)
{
    screen_destroy_event(ev);
    screen_destroy_window(win);
    screen_destroy_context(ctx);
}
