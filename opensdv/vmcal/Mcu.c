#include "Mcu.h"

void Mcu_Init(const Mcu_ConfigType *ConfigPtr)
{
    (void)ConfigPtr;
    /* QEMU arm virt: core already running, no PLL/flash programming needed. */
}

Mcu_ResetType Mcu_GetResetReason(void)
{
    return MCU_POWER_ON_RESET;  /* QEMU always boots fresh */
}

void Mcu_PerformReset(void)
{
    /* Trigger a QEMU machine reset via the virt platform's watchdog or
     * simply spin — a real implementation would write to a reset register. */
    for (;;) {}
}
