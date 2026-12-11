/* Minimal startup for STM32F4 / QEMU bare-metal.
 * Copies .data, zeros .bss, then calls main(). */
#include <stdint.h>
#include <string.h>

extern uint32_t _sidata, _sdata, _edata;
extern uint32_t _sbss, _ebss;
extern uint32_t _estack;
extern int main(void);

void Reset_Handler(void);

/* Default handler: infinite loop — prevents NULL-vector lockup */
static void Default_Handler(void) { for (;;) {} }

/* Weak aliases so application code can override any handler */
void NMI_Handler(void)       __attribute__((weak, alias("Default_Handler")));
void HardFault_Handler(void) __attribute__((weak, alias("Default_Handler")));
void MemManage_Handler(void) __attribute__((weak, alias("Default_Handler")));
void BusFault_Handler(void)  __attribute__((weak, alias("Default_Handler")));
void UsageFault_Handler(void)__attribute__((weak, alias("Default_Handler")));
void SVC_Handler(void)       __attribute__((weak, alias("Default_Handler")));
void DebugMon_Handler(void)  __attribute__((weak, alias("Default_Handler")));
void PendSV_Handler(void)    __attribute__((weak, alias("Default_Handler")));
void SysTick_Handler(void)   __attribute__((weak, alias("Default_Handler")));

/* Interrupt vector table — 16 Cortex-M core + 91 STM32F4 IRQs */
__attribute__((section(".isr_vector"), used))
static void (* const s_isr_vectors[])(void) = {
    /* Cortex-M4 core exceptions */
    (void(*)(void))&_estack,  /* 0: initial stack pointer */
    Reset_Handler,             /* 1: Reset */
    NMI_Handler,               /* 2: NMI */
    HardFault_Handler,         /* 3: HardFault */
    MemManage_Handler,         /* 4: MemManage */
    BusFault_Handler,          /* 5: BusFault */
    UsageFault_Handler,        /* 6: UsageFault */
    Default_Handler,           /* 7-10: reserved */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    SVC_Handler,               /* 11: SVCall */
    DebugMon_Handler,          /* 12: DebugMonitor */
    Default_Handler,           /* 13: reserved */
    PendSV_Handler,            /* 14: PendSV */
    SysTick_Handler,           /* 15: SysTick */
    /* STM32F4 peripheral IRQs 0..90 — all default */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler,
};

void Reset_Handler(void)
{
    uint32_t *src  = &_sidata;
    uint32_t *dst  = &_sdata;
    while (dst < &_edata) *dst++ = *src++;
    memset(&_sbss, 0, (size_t)((uintptr_t)&_ebss - (uintptr_t)&_sbss));
    main();
    for (;;);
}
