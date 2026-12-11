/* STM32L552 (RAMN board) PWM sample for the vECU PWM path.
 *
 * Configures TIM2 channel 1 as PWM mode 1 on PA0 (AF1) with a 1 kHz period and 25 % duty, then runs.
 * Renode's STM32 timer has no output pin, so the platform verifies the programmed waveform by reading
 * the timer registers (PSC, ARR, CCRx, CCMRx, CCER, CR1) rather than by sampling PA0. */
typedef unsigned int uint32_t;

#define RCC_AHB2ENR  (*(volatile uint32_t *)0x4002104Cu)
#define RCC_APB1ENR1 (*(volatile uint32_t *)0x40021058u)
#define GPIOA_MODER  (*(volatile uint32_t *)0x42020000u)
#define GPIOA_AFRL   (*(volatile uint32_t *)0x42020020u)
#define TIM2_CR1     (*(volatile uint32_t *)0x40000000u)
#define TIM2_EGR     (*(volatile uint32_t *)0x40000014u)
#define TIM2_CCMR1   (*(volatile uint32_t *)0x40000018u)
#define TIM2_CCER    (*(volatile uint32_t *)0x40000020u)
#define TIM2_PSC     (*(volatile uint32_t *)0x40000028u)
#define TIM2_ARR     (*(volatile uint32_t *)0x4000002Cu)
#define TIM2_CCR1    (*(volatile uint32_t *)0x40000034u)

__attribute__((used)) volatile uint32_t pwm_loops;

void Reset_Handler(void) {
    RCC_AHB2ENR |= 1u;                       /* GPIOA clock */
    RCC_APB1ENR1 |= 1u;                      /* TIM2 clock */
    GPIOA_MODER &= ~(3u << 0);
    GPIOA_MODER |= (2u << 0);                /* PA0 alternate function */
    GPIOA_AFRL &= ~(0xFu << 0);
    GPIOA_AFRL |= (1u << 0);                 /* AF1 = TIM2_CH1 */
    TIM2_PSC = 79;                           /* 80 MHz / 80 = 1 MHz counter clock */
    TIM2_ARR = 999;                          /* period = 1000 ticks = 1 kHz */
    TIM2_CCR1 = 250;                         /* 25 % duty */
    TIM2_CCMR1 = (6u << 4) | (1u << 3);      /* OC1M = PWM mode 1, OC1PE */
    TIM2_CCER = 1u;                          /* CC1E: output enable */
    TIM2_CR1 = (1u << 7) | 1u;               /* ARPE, CEN */
    TIM2_EGR = 1u;                           /* UG: load the preloaded registers */
    for (;;) {
        pwm_loops = pwm_loops + 1u;
    }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { (void *)0x20030000, (void *)Reset_Handler };
