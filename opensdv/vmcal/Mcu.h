#pragma once
/*
 * Mcu.h — AUTOSAR Mcu driver (SWS_Mcu) stub for QEMU arm virt.
 *
 * On real hardware Mcu_Init() programs PLLs, flash wait states and peripheral
 * clocks.  On QEMU the core is already running at boot; this shim provides the
 * standard API so BSW code that calls Mcu_Init() compiles and links unchanged.
 */
#include "Std_Types.h"

typedef uint8  Mcu_ConfigType;
typedef uint8  Mcu_ResetType;
typedef uint32 Mcu_RawResetType;

#define MCU_POWER_ON_RESET  ((Mcu_ResetType)0x00U)
#define MCU_SW_RESET        ((Mcu_ResetType)0x01U)
#define MCU_RESET_UNDEFINED ((Mcu_ResetType)0xFFU)

/* AUTOSAR Mcu API */
void          Mcu_Init(const Mcu_ConfigType *ConfigPtr);
Mcu_ResetType Mcu_GetResetReason(void);
void          Mcu_PerformReset(void);
