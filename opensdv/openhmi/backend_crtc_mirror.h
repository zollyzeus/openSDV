#pragma once
#include <stdint.h>
#include "canvas.h"

/*
 * Dual-output backend: render at any resolution to a plain-RAM canvas (compatible with QMP
 * memsave / Renode), and also mirror a downscaled copy to the PL110 CRTC so QEMU's SDL/GTK
 * display window shows the live IC content without a separate host-side viewer.
 *
 * The CRTC mirror is always 640×480 — the QEMU versatilepb pl110_versatile variant
 * initialises at this resolution and resizing to non-standard values during boot is
 * unreliable in QEMU 8.x.  Content is letterboxed/squished at the hardware level.
 * The primary canvas still renders at the full requested resolution (e.g. 1920×720)
 * and can be read back via QMP memsave for full-fidelity testing.
 *
 * Usage:
 *   HmiCanvas canvas = hmi_crtc_mirror_init(FB_BASE, CRTC_FB_BASE, W, H, HMI_COL_BG);
 *   // ... render into canvas as usual ...
 *   hmi_crtc_mirror_blit(&canvas);   // call after each frame to push downscaled copy to CRTC
 *
 * Both framebuffers must be in guest RAM with no overlap; the caller picks both addresses.
 * CRTC_FB_SIZE = 640 * 480 * 2 = 614400 bytes for the CRTC buffer allocation.
 *
 * hmi_crtc_mirror_blit() performs nearest-neighbour downsampling entirely in C (no float,
 * no divide in the inner loop) and is fast enough for a ~100ms redraw interval on ARM926.
 */

/* Fixed CRTC mirror resolution — matches QEMU versatilepb pl110_versatile default. */
#define HMI_CRTC_MIRROR_W    640
#define HMI_CRTC_MIRROR_H    480
#define HMI_CRTC_MIRROR_SIZE (HMI_CRTC_MIRROR_W * HMI_CRTC_MIRROR_H * 2)

/* Returned context — keep it alive for the life of the display. */
typedef struct {
    HmiCanvas primary;   /* full-resolution RAM canvas — render into this */
    HmiCanvas crtc;      /* downscaled PL110 canvas   — do NOT draw into this directly */
} HmiDualCanvas;

HmiDualCanvas hmi_crtc_mirror_init(uintptr_t primary_fb, uintptr_t crtc_fb,
                                    int width, int height, HmiPixel bg);

/*
 * Downsample primary → crtc (nearest-neighbour) and flush via PL110_UPBASE.
 * Call once per rendered frame, after all hmi_* draw calls are done.
 */
void hmi_crtc_mirror_blit(const HmiDualCanvas *dc);
