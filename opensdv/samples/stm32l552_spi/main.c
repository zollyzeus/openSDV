/* STM32L552 (RAMN board) SPI sample for the vECU SPI path.
 *
 * Master on SPI2 (the RAMN board's spi2). The firmware runs one transaction of SPI_BYTES bytes each
 * time the host asks for one: the host increments `spi_request`, the firmware performs a round and
 * sets `spi_done` to match. Each round clocks out the fixed bytes 0xA0+i and stores what the slave
 * clocked back in spi_rx[i]. The platform attaches a Renode Mocks.DummySPISlave to spi2 (config
 * `spi_slave`) and queues the bytes the slave returns, one per transfer.
 *
 * The host reads the results through the ELF symbols: spi_tx, spi_rx, spi_done.
 * Waits are bounded so a model that never sets a flag cannot hang a transaction. */
typedef unsigned int uint32_t;   /* freestanding build: no libc headers */

#define RCC_APB1ENR1 (*(volatile uint32_t *)0x40021058u)
#define SPI2_CR1     (*(volatile uint32_t *)0x40003800u)
#define SPI2_CR2     (*(volatile uint32_t *)0x40003804u)
#define SPI2_SR      (*(volatile uint32_t *)0x40003808u)
#define SPI2_DR      (*(volatile uint32_t *)0x4000380Cu)

#define RCC_APB1ENR1_SPI2EN (1u << 14)
#define SPI_CR1_MSTR   (1u << 2)
#define SPI_CR1_BR_2   (0u << 3)  /* fastest prescaler (f_PCLK / 2): a byte finishes well inside the bounded waits */
#define SPI_CR1_SSI    (1u << 8)
#define SPI_CR1_SSM    (1u << 9)
#define SPI_CR1_SPE    (1u << 6)
#define SPI_SR_RXNE   (1u << 0)
#define SPI_SR_TXE    (1u << 1)
#define SPI_BYTES 4
#define SPI_WAIT_MAX 100000u

__attribute__((used)) volatile uint32_t spi_tx[SPI_BYTES];
__attribute__((used)) volatile uint32_t spi_rx[SPI_BYTES];
__attribute__((used)) volatile uint32_t spi_status;   /* bit0 configured, bit1 a round completed */
__attribute__((used)) volatile uint32_t spi_request;  /* host: rounds requested */
__attribute__((used)) volatile uint32_t spi_done;     /* firmware: rounds completed */
__attribute__((used)) volatile uint32_t spi_timeouts; /* waits whose flag never set (TXE or RXNE) */
__attribute__((used)) volatile uint32_t spi_tx_timeouts; /* TXE waits that never set */
__attribute__((used)) volatile uint32_t spi_rx_timeouts; /* RXNE waits that never set */

static void spi_round(void) {
    for (uint32_t i = 0; i < SPI_BYTES; i++) {
        uint32_t out = 0xA0u + i;
        spi_tx[i] = out;

        uint32_t t = 0;
        while (t < SPI_WAIT_MAX && !(SPI2_SR & SPI_SR_TXE)) t++;
        if (!(SPI2_SR & SPI_SR_TXE)) { spi_timeouts++; spi_tx_timeouts++; }
        SPI2_DR = out;

        t = 0;
        while (t < SPI_WAIT_MAX && !(SPI2_SR & SPI_SR_RXNE)) t++;
        if (!(SPI2_SR & SPI_SR_RXNE)) { spi_timeouts++; spi_rx_timeouts++; }
        spi_rx[i] = SPI2_DR & 0xFFu;
    }
    spi_status |= 2u;
}

void Reset_Handler(void) {
    RCC_APB1ENR1 |= RCC_APB1ENR1_SPI2EN;
    for (volatile uint32_t d = 0; d < 100; d++) { }

    SPI2_CR1 = SPI_CR1_MSTR | SPI_CR1_BR_2 | SPI_CR1_SSM | SPI_CR1_SSI;
    SPI2_CR2 = 0x0700u;      /* 8-bit data size */
    SPI2_CR1 |= SPI_CR1_SPE;
    spi_status |= 1u;

    for (;;) {
        while (spi_request == spi_done) { }  /* idle until the host asks for a round */
        spi_round();
        spi_done = spi_request;
    }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = { (void *)0x20030000, (void *)Reset_Handler };
