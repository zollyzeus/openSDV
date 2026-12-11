/* Host test backend: no display. Frames go to a PPM file; input comes from a script.
 *   HU_HOST_W/H      window size (default 1280x720)
 *   HU_HOST_SCRIPT   file of lines "<ms> <x> <y> <buttons>" (pointer events; buttons 1 = left down, 0 = up),
 *                    or "<ms> quit"; times are milliseconds since start
 *   HU_HOST_DUMP     PPM path written on every present */
#include "hu_backend.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static int W = 1280, H = 720;
static uint32_t *buf;
static FILE *script;
static struct { long ms; int quit, x, y, b; int have; } next;
static struct timespec t0;

static long now_ms(void)
{
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return (t.tv_sec - t0.tv_sec) * 1000 + (t.tv_nsec - t0.tv_nsec) / 1000000;
}

static void load_next(void)
{
    char line[128]; next.have = 0;
    while (script && fgets(line, sizeof line, script)) {
        long ms; int x, y, b;
        if (sscanf(line, "%ld quit", &ms) == 1 && strstr(line, "quit")) { next.ms = ms; next.quit = 1; next.have = 1; return; }
        if (sscanf(line, "%ld %d %d %d", &ms, &x, &y, &b) == 4) { next.ms = ms; next.x = x; next.y = y; next.b = b; next.quit = 0; next.have = 1; return; }
    }
}

int hu_backend_open(int *w, int *h)
{
    if (getenv("HU_HOST_W")) W = atoi(getenv("HU_HOST_W"));
    if (getenv("HU_HOST_H")) H = atoi(getenv("HU_HOST_H"));
    buf = calloc((size_t)W * H, 4);
    if (getenv("HU_HOST_SCRIPT")) script = fopen(getenv("HU_HOST_SCRIPT"), "r");
    clock_gettime(CLOCK_MONOTONIC, &t0);
    load_next();
    *w = W; *h = H;
    return buf ? 0 : -1;
}

uint32_t *hu_backend_buffer(int *stride) { *stride = W; return buf; }

void hu_backend_present(void)
{
    const char *p = getenv("HU_HOST_DUMP");
    if (!p) return;
    FILE *f = fopen(p, "wb");
    if (!f) return;
    fprintf(f, "P6\n%d %d\n255\n", W, H);
    for (int i = 0; i < W * H; i++) { uint32_t v = buf[i]; fputc(v & 0xFF, f); fputc((v >> 8) & 0xFF, f); fputc((v >> 16) & 0xFF, f); }
    fclose(f);
}

hu_input_t hu_backend_poll(int timeout_ms)
{
    hu_input_t in = {0, 0, 0, 0};
    long deadline = now_ms() + timeout_ms;
    for (;;) {
        if (next.have && now_ms() >= next.ms) {
            if (next.quit) in.kind = 2; else { in.kind = 1; in.x = next.x; in.y = next.y; in.buttons = next.b; }
            load_next();
            return in;
        }
        if (now_ms() >= deadline) return in;
        usleep(2000);
    }
}

void hu_backend_close(void) { free(buf); if (script) fclose(script); }
