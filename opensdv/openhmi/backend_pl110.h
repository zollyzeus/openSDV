#pragma once
#include <stdint.h>

#include "canvas.h"

#define HMI_PL110_WIDTH  640
#define HMI_PL110_HEIGHT 480

/*
 * ARM PrimeCell PL110 Color LCD Controller (QEMU versatilepb/versatileab).
 *
 * hmi_pl110_init() programs the CRTC timing/control registers for a 640x480 16bpp mode backed
 * by RAM at `fb_base` (the caller picks this address — typically a `_fb_base` symbol the linker
 * script reserves, as versatilepb.ld does), clears it to `bg`, and returns a Canvas over it.
 * The caller owns nothing else about the panel — every draw call after this goes through the
 * generic canvas.h API.
 *
 * hmi_pl110_init_res() is the same thing at an arbitrary resolution: PL110's LCDTiming0/
 * LCDTiming1 registers encode width/height directly (cols = ((TIM0 & 0xFC) + 4) * 4, rows =
 * (TIM1 & 0x3FF) + 1 — read out of QEMU's own pl110.c model, not guessed), so any width that is
 * a multiple of 4 and any height up to 1024 is achievable on real PL110 hardware too, not just
 * in this emulator. `width` and `height` are rounded to the nearest value the hardware can
 * represent exactly; check the returned HmiCanvas's own `width`/`height` rather than assuming
 * your request was honored exactly.
 */
HmiCanvas hmi_pl110_init(uintptr_t fb_base, HmiPixel bg);
HmiCanvas hmi_pl110_init_res(uintptr_t fb_base, int width, int height, HmiPixel bg);
