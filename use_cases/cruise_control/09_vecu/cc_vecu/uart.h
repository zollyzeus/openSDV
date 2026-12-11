#pragma once
/* PL011 UART0 on versatilepb at 0x101f1000, 24 MHz ref clock */

void uart_init(void);
int  uart_getc(void);     /* non-blocking: returns -1 if FIFO empty */
void uart_putc(char c);   /* blocking transmit */
void uart_puts(const char *s);
