#include "backend_pl110.h"

#define PL110_BASE   0x10120000UL
#define PL110_TIM0   (*(volatile uint32_t *)(PL110_BASE + 0x00))
#define PL110_TIM1   (*(volatile uint32_t *)(PL110_BASE + 0x04))
#define PL110_TIM2   (*(volatile uint32_t *)(PL110_BASE + 0x08))
#define PL110_TIM3   (*(volatile uint32_t *)(PL110_BASE + 0x0C))
#define PL110_UPBASE (*(volatile uint32_t *)(PL110_BASE + 0x10))
#define PL110_LPBASE (*(volatile uint32_t *)(PL110_BASE + 0x14))
#define PL110_CTRL   (*(volatile uint32_t *)(PL110_BASE + 0x18))

/* Porch/sync timing bits (everything outside the width/height-encoding low bits) taken from the
 * known-working 640x480 profile; only the width/height fields change per resolution. */
#define TIM0_PORCH_BITS 0x3F1F3F00UL  /* TIM0 with the low byte (width field) zeroed */
#define TIM1_PORCH_BITS 0x090B6000UL  /* TIM1 with the low 10 bits (height field) zeroed */

HmiCanvas hmi_pl110_init_res(uintptr_t fb_base, int width, int height, HmiPixel bg)
{
    /* cols = ((TIM0 & 0xFC) + 4) * 4  =>  TIM0 field = cols/4 - 4, rounded to a multiple of 4 */
    int tim0_field = (width / 4 - 4) & 0xFC;
    int actual_width = (tim0_field + 4) * 4;

    /* rows = (TIM1 & 0x3FF) + 1 */
    int tim1_field = (height - 1) & 0x3FF;
    int actual_height = tim1_field + 1;

    HmiCanvas c = { actual_width, actual_height, (HmiPixel *)fb_base };

    for (int i = 0; i < c.width * c.height; i++)
        c.pixels[i] = bg;

    PL110_TIM0  = TIM0_PORCH_BITS | (uint32_t)tim0_field;
    PL110_TIM1  = TIM1_PORCH_BITS | (uint32_t)tim1_field;
    PL110_TIM2  = 0x067F1800UL;
    PL110_TIM3  = 0x00000000UL;
    PL110_UPBASE = (uint32_t)fb_base;
    PL110_LPBASE = 0;

    /* Enable: LcdEn | 16bpp (4<<1) | TFT */
    PL110_CTRL = (1u << 0) | (4u << 1) | (1u << 5);

    /* Short settle delay */
    for (volatile int i = 0; i < 200000; i++) (void)i;

    /* Power on */
    PL110_CTRL |= (1u << 11);

    return c;
}

HmiCanvas hmi_pl110_init(uintptr_t fb_base, HmiPixel bg)
{
    return hmi_pl110_init_res(fb_base, HMI_PL110_WIDTH, HMI_PL110_HEIGHT, bg);
}
