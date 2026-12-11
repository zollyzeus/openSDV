#include "Uart_Mcal.h"
/* Pull in the bare-metal PL011 driver — path resolved by -I flags at build time */
#include "uart.h"

void Uart_Init(void)
{
    uart_init();
}

Std_ReturnType Uart_Write(Uart_ChannelType ch, uint8 byte)
{
    (void)ch;
    uart_putc((char)byte);
    return UART_E_OK;
}

sint16 Uart_Read(Uart_ChannelType ch)
{
    (void)ch;
    return (sint16)uart_getc();  /* uart_getc returns -1 when empty */
}
