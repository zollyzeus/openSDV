#pragma once
#include <stddef.h>
#include <stdint.h>
#include "canvas.h"

/*
 * Linux /dev/fb0 backend — for a real embedded Linux board (e.g. the Embest
 * Sabre Lite HIL target) with no X11/Wayland, just a raw framebuffer device.
 *
 * Renders into an off-screen XRGB8888 canvas at (width, height) and converts
 * to the panel's native pixel format (queried via FBIOGET_VSCREENINFO, not
 * assumed) on hmi_fbdev_blit(). Reconstructed from the symbol names
 * (hmi_fbdev_init/_blit/_close) and the "fbdev: fb0 %dx%d %dbpp, primary
 * canvas %dx%d" log string found in the previously-built
 * /opt/hil/bin/ic_hil_openhmi binary on the Sabre Lite board (its original
 * source was never committed) — same API shape as backend_ram.h/
 * backend_crtc_mirror.h in this directory.
 */
typedef struct {
    HmiCanvas canvas;     /* off-screen XRGB8888 canvas — render into this */
    int       fd;
    void     *fb_mem;
    size_t    fb_mem_len;
    int       fb_xres, fb_yres, fb_bpp;
    int       fb_line_len;
    int       y_off;      /* vertical centering offset (panel rows above the canvas) */
    int       r_off, g_off, b_off;   /* bit offsets of R/G/B in the native pixel */
    int       r_len, g_len, b_len;   /* bit lengths of R/G/B in the native pixel */
} HmiFbdev;

/* Opens path (e.g. "/dev/fb0"), queries its real mode, allocates an
 * off-screen canvas at (width, height) <= the panel's real resolution. */
HmiFbdev hmi_fbdev_init(const char *path, int width, int height, HmiPixel bg);

/* Converts the off-screen canvas to the panel's native format and writes it
 * into the mapped framebuffer, vertically centered on the panel (equal
 * padding above and below) when the canvas is shorter than the panel, e.g.
 * 1920x720 centered on a 1920x1080 panel — 180px of padding top and bottom. */
void hmi_fbdev_blit(HmiFbdev *fb);

void hmi_fbdev_close(HmiFbdev *fb);
