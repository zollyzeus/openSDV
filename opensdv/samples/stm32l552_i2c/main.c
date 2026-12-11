/* STM32L552 (RAMN board) I2C sample for the vECU I2C path.
 *
 * I2C1 is the master. The firmware runs one transaction each time the host sets `i2c_request`: it writes three
 * bytes (a register pointer and a fixed pattern) to the 7-bit address in `i2c_addr`, then reads two bytes back
 * with a repeated start, and stores the outcome in the volatile globals below. The platform reads and writes them
 * through the ELF symbols. The slave at 0x50 is a scripted Renode peripheral (i2c_slave.repl); its answers are
 * queued by the platform's I2C drive API before each request.
 *
 * Register layout: the STM32F1-style I2C block (CR1, CR2, CCR, TRISE, DR, SR1, SR2) that Renode models for i2c1
 * on the STM32L552 (stm32l552.repl uses I2C.STM32F1_I2C). Real STM32L5 silicon uses the I2C v2 layout
 * (TIMINGR, ISR, TXDR, RXDR), which this sample does not target. */
typedef unsigned int uint32_t;
typedef unsigned char uint8_t;

#define RCC_AHB2ENR   (*(volatile uint32_t *)0x4002104Cu)
#define RCC_APB1ENR1  (*(volatile uint32_t *)0x40021058u)
#define GPIOB_MODER   (*(volatile uint32_t *)0x42020400u)
#define GPIOB_OTYPER  (*(volatile uint32_t *)0x42020404u)
#define GPIOB_AFRH    (*(volatile uint32_t *)0x42020424u)
#define I2C1_CR1      (*(volatile uint32_t *)0x40005400u)
#define I2C1_CR2      (*(volatile uint32_t *)0x40005404u)
#define I2C1_CCR      (*(volatile uint32_t *)0x4000541Cu)
#define I2C1_TRISE    (*(volatile uint32_t *)0x40005420u)
#define I2C1_DR       (*(volatile uint32_t *)0x40005410u)
#define I2C1_SR1      (*(volatile uint32_t *)0x40005414u)
#define I2C1_SR2      (*(volatile uint32_t *)0x40005418u)

#define CR1_PE     (1u << 0)
#define CR1_START  (1u << 8)
#define CR1_STOP   (1u << 9)
#define CR1_ACK    (1u << 10)
#define SR1_SB     (1u << 0)
#define SR1_ADDR   (1u << 1)
#define SR1_BTF    (1u << 2)
#define SR1_RXNE   (1u << 6)
#define SR1_TXE    (1u << 7)
#define SR1_AF     (1u << 10)

#define WAIT_LIMIT 200000u
#define ERR_NONE    0u
#define ERR_TIMEOUT 1u   /* no flag arrived: bus or peripheral stuck */
#define ERR_NACK    2u   /* the addressed slave did not acknowledge */
#define ERR_OTHER   3u   /* an error during a later byte */

#define TX_LEN 3u
#define RX_LEN 2u

/* Host interface: the platform writes i2c_addr and then sets i2c_request; the firmware clears i2c_request when the
 * transaction has finished. Results are in the other globals. */
__attribute__((used)) volatile uint32_t i2c_request;     /* 1 = run a transaction */
__attribute__((used)) volatile uint32_t i2c_addr;        /* 7-bit slave address */
__attribute__((used)) volatile uint32_t i2c_done;        /* transactions completed */
__attribute__((used)) volatile uint32_t i2c_errors;      /* transactions that ended in an error */
__attribute__((used)) volatile uint32_t i2c_last_error;  /* 0 ok, 1 timeout, 2 NACK, 3 other */
__attribute__((used)) volatile uint8_t  i2c_tx[TX_LEN];  /* bytes the master wrote in the last transaction */
__attribute__((used)) volatile uint8_t  i2c_rx[RX_LEN];  /* bytes the master read in the last transaction */

/* Wait until SR1 has `mask` set. An acknowledge failure is cleared and reported as NACK. */
static uint32_t wait_sr1(uint32_t mask) {
    for (uint32_t n = 0; n < WAIT_LIMIT; n++) {
        uint32_t sr1 = I2C1_SR1;
        if (sr1 & SR1_AF) {
            I2C1_SR1 = sr1 & ~SR1_AF;
            return ERR_NACK;
        }
        if (sr1 & mask) return ERR_NONE;
    }
    return ERR_TIMEOUT;
}

static uint32_t transfer(uint32_t addr, const uint8_t *tx, uint32_t txn, uint8_t *rx, uint32_t rxn) {
    uint32_t err;
    /* write phase */
    I2C1_CR1 |= CR1_START;
    if ((err = wait_sr1(SR1_SB))) return err;
    I2C1_DR = (addr << 1);
    if ((err = wait_sr1(SR1_ADDR))) return err;
    (void)I2C1_SR1; (void)I2C1_SR2;                   /* clear ADDR */
    for (uint32_t i = 0; i < txn; i++) {
        if ((err = wait_sr1(SR1_TXE))) return err;
        I2C1_DR = tx[i];
    }
    if ((err = wait_sr1(SR1_BTF))) return err;
    /* read phase, after a repeated start */
    I2C1_CR1 |= CR1_START;
    if ((err = wait_sr1(SR1_SB))) return err;
    I2C1_DR = (addr << 1) | 1u;
    if ((err = wait_sr1(SR1_ADDR))) return err;
    (void)I2C1_SR1; (void)I2C1_SR2;
    for (uint32_t i = 0; i < rxn; i++) {
        if (i == rxn - 1) {                           /* last byte: NACK it and stop */
            I2C1_CR1 &= ~CR1_ACK;
            I2C1_CR1 |= CR1_STOP;
        }
        if ((err = wait_sr1(SR1_RXNE))) return err;
        rx[i] = (uint8_t)I2C1_DR;
    }
    return ERR_NONE;
}

void Reset_Handler(void) {
    RCC_AHB2ENR |= (1u << 1);                         /* GPIOB clock */
    RCC_APB1ENR1 |= (1u << 21);                       /* I2C1 clock */
    GPIOB_MODER &= ~((3u << 16) | (3u << 18));
    GPIOB_MODER |= (2u << 16) | (2u << 18);           /* PB8 (SCL), PB9 (SDA): alternate function */
    GPIOB_OTYPER |= (1u << 8) | (1u << 9);            /* open drain */
    GPIOB_AFRH &= ~((0xFu << 0) | (0xFu << 4));
    GPIOB_AFRH |= (4u << 0) | (4u << 4);              /* AF4 = I2C1 */
    I2C1_CR1 = 0;
    I2C1_CR2 = 4;                                     /* peripheral clock 4 MHz */
    I2C1_CCR = 20;                                    /* 100 kHz standard mode */
    I2C1_TRISE = 5;
    I2C1_CR1 = CR1_PE | CR1_ACK;

    static const uint8_t pattern[TX_LEN] = { 0x10, 0xA5, 0x5A };
    uint8_t rx[RX_LEN] = { 0, 0 };
    for (uint32_t i = 0; i < TX_LEN; i++) i2c_tx[i] = pattern[i];

    for (;;) {
        while (i2c_request == 0u) { }                 /* wait for the host */
        uint32_t err = transfer(i2c_addr, pattern, TX_LEN, rx, RX_LEN);
        if (err) {                                    /* after a NACK or timeout: reset the peripheral's state machine */
            I2C1_CR1 = 0;
            I2C1_CR1 = CR1_PE | CR1_ACK;
        }
        for (uint32_t i = 0; i < RX_LEN; i++) i2c_rx[i] = err ? 0u : rx[i];  /* no data after an error */
        i2c_last_error = err;
        if (err) i2c_errors = i2c_errors + 1u;
        i2c_done = i2c_done + 1u;
        i2c_request = 0u;
    }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { (void *)0x20030000, (void *)Reset_Handler };
