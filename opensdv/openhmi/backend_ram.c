#include "backend_ram.h"

HmiCanvas hmi_ram_init(uintptr_t fb_base, int width, int height, HmiPixel bg)
{
    HmiCanvas c = { width, height, (HmiPixel *)fb_base };
    for (int i = 0; i < width * height; i++)
        c.pixels[i] = bg;
    return c;
}
