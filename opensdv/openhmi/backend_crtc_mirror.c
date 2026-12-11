#include "backend_crtc_mirror.h"
#include "backend_pl110.h"
#include "backend_ram.h"

/* PL110 register used to flush — same as backend_pl110.c */
#define PL110_BASE   0x10120000UL
#define PL110_UPBASE (*(volatile uint32_t *)(PL110_BASE + 0x10))

HmiDualCanvas hmi_crtc_mirror_init(uintptr_t primary_fb, uintptr_t crtc_fb,
                                    int width, int height, HmiPixel bg)
{
    HmiDualCanvas dc;
    dc.primary = hmi_ram_init(primary_fb, width, height, bg);
    /* CRTC mirror is always 640x480 — the PL110 pl110_versatile on QEMU versatilepb
     * initialises at this resolution and resizing to non-standard values is unreliable.
     * Content is letterboxed / squished at the hardware level; the primary canvas
     * still renders at the full 1920x720 for QMP capture and testing. */
    dc.crtc = hmi_pl110_init(crtc_fb, bg);
    return dc;
}

void hmi_crtc_mirror_blit(const HmiDualCanvas *dc)
{
    const HmiCanvas *src = &dc->primary;
    const HmiCanvas *dst = &dc->crtc;

    int sw = src->width,  sh = src->height;
    int dw = dst->width,  dh = dst->height;

    /*
     * Nearest-neighbour scale using integer step accumulators — no divide in the inner loop.
     * step_x/y are src increments per dst pixel, in 16.16 fixed point.
     */
    uint32_t step_x = (uint32_t)((sw << 16) / dw);
    uint32_t step_y = (uint32_t)((sh << 16) / dh);

    uint32_t fy = 0;
    for (int dy = 0; dy < dh; dy++) {
        int sy = (int)(fy >> 16);
        if (sy >= sh) sy = sh - 1;
        const HmiPixel *src_row = src->pixels + (sy * sw);
        HmiPixel       *dst_row = dst->pixels + (dy * dw);
        uint32_t fx = 0;
        for (int dx = 0; dx < dw; dx++) {
            int sx = (int)(fx >> 16);
            if (sx >= sw) sx = sw - 1;
            dst_row[dx] = src_row[sx];
            fx += step_x;
        }
        fy += step_y;
    }

    /* Tell the PL110 CRTC to re-read from the framebuffer base (already set by init; this
     * write is a no-op on real hardware but wakes QEMU's dirty-rect tracking). */
    PL110_UPBASE = (uint32_t)(uintptr_t)dst->pixels;
}
