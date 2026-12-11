#pragma once
#include <stdint.h>

/*
 * ramfb — QEMU ramfb device initialisation via fw_cfg.
 *
 * Tells QEMU to map a guest RAM framebuffer directly to the SDL/GTK window
 * at any resolution, with no PL110 CRTC limitation.
 *
 * Usage:
 *   ramfb_init(FB_BASE, 1920, 720);
 *   // then render into FB_BASE as usual with hmi_ram_init()
 *
 * Must be called once before the first display frame.
 * QEMU must be started with -device ramfb.
 */
void ramfb_init(uintptr_t fb_phys, uint32_t width, uint32_t height);
