/* STM32F4 digital I/O sample for the vECU DIO path: copies input PA0 to output PA5 in a loop.
 * The platform drives PA0 (GPIO input) and reads PA5 (output data register). */
#define RCC_AHB1ENR (*(volatile unsigned int *)0x40023830u)
#define GPIOA_MODER (*(volatile unsigned int *)0x40020000u)
#define GPIOA_IDR   (*(volatile unsigned int *)0x40020010u)
#define GPIOA_ODR   (*(volatile unsigned int *)0x40020014u)

__attribute__((used)) volatile unsigned int loop_count;

void Reset_Handler(void) {
    RCC_AHB1ENR |= 1u;                       /* GPIOA clock */
    GPIOA_MODER &= ~(3u << 0);               /* PA0 input (reset value, set explicitly) */
    GPIOA_MODER &= ~(3u << 10);
    GPIOA_MODER |= (1u << 10);               /* PA5 output */
    loop_count = 0;
    for (;;) {
        unsigned int in = (GPIOA_IDR >> 0) & 1u;
        unsigned int out = GPIOA_ODR & ~(1u << 5);
        GPIOA_ODR = out | (in << 5);
        loop_count = loop_count + 1;
    }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { (void *)0x20030000, (void *)Reset_Handler };
