/* STM32F429 LCD sample for the vECU display path: LTDC layer 1 scans out a 160x96 RGB565 framebuffer.
 * The framebuffer is the symbol `opensdv_fb`, which the platform reads to render the virtual display. */
#include <stdint.h>

#define RCC_APB2ENR (*(volatile uint32_t *)0x40023844u)
#define LTDC_GCR    (*(volatile uint32_t *)0x40016818u)
#define LTDC_SRCR   (*(volatile uint32_t *)0x40016824u)
#define L1_CR       (*(volatile uint32_t *)0x40016884u)
#define L1_WHPCR    (*(volatile uint32_t *)0x40016888u)
#define L1_WVPCR    (*(volatile uint32_t *)0x4001688Cu)
#define L1_PFCR     (*(volatile uint32_t *)0x40016894u)
#define L1_CFBAR    (*(volatile uint32_t *)0x400168ACu)
#define L1_CFBLR    (*(volatile uint32_t *)0x400168B0u)
#define L1_CFBLNR   (*(volatile uint32_t *)0x400168B4u)
#define USART1_SR   (*(volatile uint32_t *)0x40011000u)
#define USART1_DR   (*(volatile uint32_t *)0x40011004u)
#define USART1_BRR  (*(volatile uint32_t *)0x40011008u)
#define USART1_CR1  (*(volatile uint32_t *)0x4001100Cu)
#define RCC_APB2ENR_USART1 (1u << 4)
#define TXE (1u << 7)

#define FB_W 160
#define FB_H 96

__attribute__((section(".fb"), aligned(4))) uint16_t opensdv_fb[FB_W * FB_H];

static void uart_puts(const char *s) {
    while (*s) {
        while (!(USART1_SR & TXE)) { }
        USART1_DR = (uint32_t)*s++;
    }
}

void Reset_Handler(void) {
    RCC_APB2ENR |= RCC_APB2ENR_USART1 | (1u << 26);   /* USART1 and LTDC clocks */
    USART1_BRR = 0x0683u;
    USART1_CR1 = (1u << 13) | (1u << 3);
    uart_puts("OPENSDV_LCD_BOOT_OK\r\n");

    /* paint: red background, white band in the middle, green frame */
    for (int y = 0; y < FB_H; y++) {
        for (int x = 0; x < FB_W; x++) {
            uint16_t c = 0xF800;                              /* RGB565 red */
            if (y >= 36 && y < 60) c = 0xFFFF;                /* white band */
            if (x < 2 || x >= FB_W - 2 || y < 2 || y >= FB_H - 2) c = 0x07E0; /* green border */
            opensdv_fb[y * FB_W + x] = c;
        }
    }

    /* LTDC: enable, layer 1 window, RGB565, framebuffer address/pitch, enable and reload */
    LTDC_GCR |= 1u;
    L1_WHPCR = (1u) | ((uint32_t)FB_W << 16);
    L1_WVPCR = (1u) | ((uint32_t)FB_H << 16);
    L1_PFCR = 2u;
    L1_CFBAR = (uint32_t)(uintptr_t)opensdv_fb;
    L1_CFBLR = ((uint32_t)(FB_W * 2) << 16) | (uint32_t)(FB_W * 2 + 3);
    L1_CFBLNR = FB_H;
    L1_CR = 1u;
    LTDC_SRCR = 1u;

    uart_puts("LCD frame drawn\r\n");
    for (;;) { }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { (void *)0x20030000, (void *)Reset_Handler };
