/* STM32L552 (RAMN board) ADC sample for the vECU ADC path.
 *
 * Converts every ADC channel 0..18 in turn (polled, software-triggered, one channel per regular
 * sequence) and stores each raw result in adc_raw[channel]. The platform stimulates a channel with
 * the Renode monitor command `sysbus.adc1 SetVoltage <mV> <channel>` and reads adc_raw back through
 * the ELF symbol. Waits are bounded so a model that never sets a flag cannot hang the firmware. */
typedef unsigned int uint32_t;   /* freestanding build: no libc headers */

#define RCC_AHB2ENR (*(volatile uint32_t *)0x4002104Cu)
#define ADC1_ISR    (*(volatile uint32_t *)0x42028000u)
#define ADC1_CR     (*(volatile uint32_t *)0x42028008u)
#define ADC1_SQR1   (*(volatile uint32_t *)0x42028030u)
#define ADC1_DR     (*(volatile uint32_t *)0x42028040u)

#define ADC_CR_ADEN     (1u << 0)
#define ADC_CR_ADSTART  (1u << 2)
#define ADC_CR_DEEPPWD  (1u << 29)
#define ADC_CR_ADVREGEN (1u << 28)
#define ADC_CR_ADCAL    (1u << 31)
#define ADC_ISR_ADRDY   (1u << 0)
#define ADC_ISR_EOC     (1u << 2)
#define ADC_CHANNELS    19

__attribute__((used)) volatile uint32_t adc_raw[ADC_CHANNELS];
__attribute__((used)) volatile uint32_t adc_status;   /* bit0 calibrated, bit1 ready, bit2 channels converted */
__attribute__((used)) volatile uint32_t adc_passes;   /* completed full scans of all channels */
__attribute__((used)) volatile uint32_t adc_timeouts; /* conversions whose EOC never set */

static void spin(volatile uint32_t n) { while (n--) { } }

void Reset_Handler(void) {
    RCC_AHB2ENR |= (1u << 13);                       /* ADC12 clock */
    spin(100);

    ADC1_CR &= ~ADC_CR_DEEPPWD;
    ADC1_CR |= ADC_CR_ADVREGEN;
    spin(1000);

    /* Calibration (bounded wait: the status is reported, the firmware continues either way) */
    ADC1_CR |= ADC_CR_ADCAL;
    for (uint32_t t = 0; t < 100000 && (ADC1_CR & ADC_CR_ADCAL); t++) { }
    if (!(ADC1_CR & ADC_CR_ADCAL)) adc_status |= 1u;

    /* Enable the ADC and wait for ready */
    ADC1_ISR = ADC_ISR_ADRDY;
    ADC1_CR |= ADC_CR_ADEN;
    for (uint32_t t = 0; t < 100000 && !(ADC1_ISR & ADC_ISR_ADRDY); t++) { }
    if (ADC1_ISR & ADC_ISR_ADRDY) adc_status |= 2u;

    for (;;) {
        for (uint32_t ch = 0; ch < ADC_CHANNELS; ch++) {
            ADC1_SQR1 = (ch << 6);                   /* L = 0 (one conversion), SQ1 = channel */
            ADC1_ISR = ADC_ISR_EOC;
            ADC1_CR |= ADC_CR_ADSTART;
            for (uint32_t t = 0; t < 100000 && !(ADC1_ISR & ADC_ISR_EOC); t++) { }
            if (!(ADC1_ISR & ADC_ISR_EOC)) adc_timeouts++;
            adc_raw[ch] = ADC1_DR & 0xFFFu;          /* 12-bit result */
        }
        adc_status |= 4u;
        adc_passes = adc_passes + 1u;
    }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { (void *)0x20030000, (void *)Reset_Handler };
