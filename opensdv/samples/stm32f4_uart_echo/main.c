/* STM32F4 UART RX/TX sample: unlike stm32f4_hello (TX only, console output), this firmware enables
 * the USART2 receiver too, so the platform can inject bytes into the vECU over the same UART bridge
 * used for console output, and the firmware's reaction is observable both on the wire (an echo) and
 * through named variables (uart_rx_count, uart_last_byte), the same readback pattern ADC and DIO use. */
#define USART2_SR (*(volatile unsigned int *)0x40004400u)
#define USART2_DR (*(volatile unsigned int *)0x40004404u)
#define RXNE (1u << 5)
#define TXE  (1u << 7)
#define RCC_APB1ENR (*(volatile unsigned int *)0x40023840u)
#define USART2_BRR (*(volatile unsigned int *)0x40004408u)
#define USART2_CR1 (*(volatile unsigned int *)0x4000440Cu)

extern unsigned int _estack;

__attribute__((used)) volatile unsigned int uart_rx_count;
__attribute__((used)) volatile unsigned int uart_last_byte;
extern void Reset_Handler(void);

static void uart_putc(char c) {
    while (!(USART2_SR & TXE)) { }
    USART2_DR = (unsigned int)c;
}

static void uart_puts(const char *s) {
    while (*s) uart_putc(*s++);
}

void Reset_Handler(void) {
    uart_rx_count = 0;
    uart_last_byte = 0;
    RCC_APB1ENR |= (1u << 17);              /* USART2 clock */
    USART2_BRR = 0x0683u;                   /* baud divider (96 MHz / 9600 approx) */
    USART2_CR1 = (1u << 13) | (1u << 3) | (1u << 2);  /* UE | TE | RE */
    uart_puts("OPENSDV_VECU_BOOT_OK\r\n");
    uart_puts("UART echo ready\r\n");
    for (;;) {
        if (USART2_SR & RXNE) {
            unsigned int byte = USART2_DR & 0xFF;
            uart_last_byte = byte;
            uart_rx_count = uart_rx_count + 1;
            uart_putc('[');
            uart_putc((char)byte);
            uart_putc(']');
        }
    }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { &_estack, (void *)Reset_Handler };
