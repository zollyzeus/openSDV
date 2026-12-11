#include "uart.h"
#include <stdint.h>

/* PL011 UART0 — default is QEMU arm virt; override with -DUART0_BASE=0x... for other boards */
#ifndef UART0_BASE
#define UART0_BASE  0x09000000UL   /* QEMU arm virt */
#endif

#define UART_DR     (*(volatile uint32_t *)(UART0_BASE + 0x00))
#define UART_FR     (*(volatile uint32_t *)(UART0_BASE + 0x18))
#define UART_IBRD   (*(volatile uint32_t *)(UART0_BASE + 0x24))
#define UART_FBRD   (*(volatile uint32_t *)(UART0_BASE + 0x28))
#define UART_LCRH   (*(volatile uint32_t *)(UART0_BASE + 0x2C))
#define UART_CR     (*(volatile uint32_t *)(UART0_BASE + 0x30))

#define FR_RXFE  (1u << 4)   /* receive FIFO empty */
#define FR_TXFF  (1u << 5)   /* transmit FIFO full  */

void uart_init(void)
{
    UART_CR   = 0;           /* disable while configuring */
    /* 115200 baud @ 24 MHz ref: IBRD=13, FBRD=1 */
    UART_IBRD = 13;
    UART_FBRD = 1;
    UART_LCRH = 0x70;        /* 8-bit, 1 stop, FIFO enabled */
    UART_CR   = 0x0301;      /* UARTEN | TXE | RXE */
}

int uart_getc(void)
{
    if (UART_FR & FR_RXFE) return -1;
    return (int)(UART_DR & 0xFFu);
}

void uart_putc(char c)
{
    while (UART_FR & FR_TXFF) {}
    UART_DR = (uint32_t)(unsigned char)c;
}

void uart_puts(const char *s)
{
    while (*s) uart_putc(*s++);
}
