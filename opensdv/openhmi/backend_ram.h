#pragma once
#include <stdint.h>

#include "canvas.h"

/*
 * Plain-RAM backend: a Canvas over a fixed memory address with no display-controller
 * programming at all. This is the Renode-compatible backend — opensdv.targets.targets.
 * RenodeTarget.screen() already captures a running MCU target's display by reading raw RGB565
 * bytes straight out of guest memory at a configured address (see its `ReadBytes` call and the
 * matching `display: {symbol, width, height}` ECU config resolved in opensdv/targets/vecu.py);
 * firmware using this backend needs no further Renode-side code at all, just a build that
 * exports a symbol at `fb_base` (`opensdv_fb` by default) for the host to find.
 */
HmiCanvas hmi_ram_init(uintptr_t fb_base, int width, int height, HmiPixel bg);
