/* Minimal AArch64 image for QEMU 'virt': prints over the PL011 UART at 0x09000000, then counts.
 * tick_count and opensdv_setpoint are named variables the platform reads and writes through the GDB stub. */
#define UART_DR (*(volatile unsigned int *)0x09000000u)
#define UART_FR (*(volatile unsigned int *)0x09000018u)
#define TXFF (1u << 5)

__attribute__((used)) volatile unsigned int tick_count;
__attribute__((used)) volatile unsigned int opensdv_setpoint;

static void uart_puts(const char *s) {
    while (*s) {
        while (UART_FR & TXFF) { }
        UART_DR = (unsigned int)*s++;
    }
}

void _start(void) {
    opensdv_setpoint = 5;
    tick_count = 0;
    uart_puts("OPENSDV_MPU_BOOT_OK\r\n");
    uart_puts("Hello from AArch64 virtual MPU\r\n");
    for (;;) { tick_count = tick_count + opensdv_setpoint; }
}
