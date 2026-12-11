/* Minimal STM32F4 firmware for the vECU smoke test: prints over USART2 (TXE polling), then loops. */
#define USART2_SR (*(volatile unsigned int *)0x40004400u)
#define USART2_DR (*(volatile unsigned int *)0x40004404u)
#define TXE (1u << 7)
#define RCC_APB1ENR (*(volatile unsigned int *)0x40023840u)
#define USART2_BRR (*(volatile unsigned int *)0x40004408u)
#define USART2_CR1 (*(volatile unsigned int *)0x4000440Cu)

extern unsigned int _estack;

/* Named variables the platform reads and writes (virtual ECU variable access). */
__attribute__((used)) volatile unsigned int tick_count;
__attribute__((used)) volatile unsigned int opensdv_setpoint;  /* set in Reset_Handler (no .data copy) */
extern void Reset_Handler(void);

static void uart_puts(const char *s) {
    while (*s) {
        while (!(USART2_SR & TXE)) { }
        USART2_DR = (unsigned int)*s++;
    }
}

void Reset_Handler(void) {
    opensdv_setpoint = 5;
    tick_count = 0;
    RCC_APB1ENR |= (1u << 17);      /* USART2 clock */
    USART2_BRR = 0x0683u;           /* baud divider (96 MHz / 9600 approx) */
    USART2_CR1 = (1u << 13) | (1u << 3); /* UE | TE */
    uart_puts("OPENSDV_VECU_BOOT_OK\r\n");
    uart_puts("Hello from STM32F4 virtual ECU\r\n");
    for (;;) { tick_count = tick_count + opensdv_setpoint; }  /* setpoint = increment per pass */
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { &_estack, (void *)Reset_Handler };
