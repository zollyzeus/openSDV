#pragma once
/*
 * Uart_Mcal.h — AUTOSAR-style UART driver shim for QEMU arm virt PL011.
 *
 * Wraps the bare-metal uart.h so BSW/SWC code uses AUTOSAR naming conventions
 * while the actual I/O goes through the same PL011 implementation.
 *
 * Channel 0 maps to the single PL011 UART on the virt machine.
 */
#include "Std_Types.h"

typedef uint8 Uart_ChannelType;

#define UART_CHANNEL_0 ((Uart_ChannelType)0)

/* AUTOSAR-style return */
#define UART_E_OK     E_OK
#define UART_E_NOT_OK E_NOT_OK

void          Uart_Init(void);
Std_ReturnType Uart_Write(Uart_ChannelType ch, uint8 byte);
sint16         Uart_Read(Uart_ChannelType ch);   /* returns byte or -1 if empty */
