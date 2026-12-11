/*
 * Eth_Mcal.c — Bare-metal RTL8139 Ethernet driver for QEMU arm virt.
 *
 * PCI discovery uses the same PCIe ECAM as Can_Mcal.c (arm virt only).
 * BAR allocations start at ETH_PCI_MMIO_BASE (0x11000000) to stay clear of
 * Can_Mcal.c's allocations which start at 0x10000000.
 *
 * RTL8139 register map (MMIO BAR1, 256 bytes, byte/word/dword access):
 *   0x00  ID0-5   MAC address (6 bytes read-only)
 *   0x08  MAR0-7  Multicast address hash registers (set all 0xFF for promiscuous)
 *   0x37  CMD     Command register (bit4=RST reset, bit3=RE rx enable)
 *   0x38  CAPR    Current Address of Packet Read (16-bit, write-only)
 *   0x3A  CBR     Current Buffer Address (16-bit, read-only, hardware write)
 *   0x3C  IMR     Interrupt Mask Register (clear to disable all)
 *   0x3E  ISR     Interrupt Status Register (write 0xFFFF to clear all)
 *   0x44  RCR     Receive Config Register
 *   0x30  RBSTART RX buffer start (32-bit physical address)
 *
 * RX ring layout (8 KB ring, each packet prepended with):
 *   bytes 0-1: RX status (little-endian; bit0=ROK)
 *   bytes 2-3: packet length including 4-byte FCS (little-endian)
 *   bytes 4+:  Ethernet frame including FCS
 *   (padded to DWORD boundary)
 */

#include "Eth_Mcal.h"
#include <string.h>
#include <stddef.h>

/* PCIe ECAM (arm virt only — no versatilepb variant needed for IC vECU) */
#define ECAM_BASE       0x3f000000UL
#define ETH_PCI_MMIO_BASE 0x11000000UL  /* separate pool from Can_Mcal */

static inline volatile uint32_t *eth_pci_cfg(uint8_t dev, uint8_t fn, uint8_t reg)
{
    return (volatile uint32_t *)(ECAM_BASE +
            ((uint32_t)dev << 15u) + ((uint32_t)fn << 12u) + ((uint32_t)reg & 0xFFCu));
}

#define PCI_CFG_VENDOR  0x00u
#define PCI_CFG_COMMAND 0x04u
#define PCI_CFG_BAR0    0x10u
#define PCI_CMD_MEM_EN  0x0002u
#define PCI_CMD_BUS_MAST 0x0004u

#define RTL_VID  0x10ECu
#define RTL_DID  0x8139u

/* RTL8139 register offsets (from MMIO BAR1 base) */
#define RTL_CMD     0x37u
#define RTL_RBSTART 0x30u
#define RTL_CAPR    0x38u
#define RTL_CBR     0x3Au
#define RTL_IMR     0x3Cu
#define RTL_ISR     0x3Eu
#define RTL_RCR     0x44u
#define RTL_MAR0    0x08u

/* RTL_CMD bits */
#define CMD_RST  0x10u
#define CMD_RE   0x08u

/* RTL_RCR bits */
#define RCR_AAP  0x01u   /* Accept All Packets (promiscuous) */
#define RCR_APM  0x02u   /* Accept Physical Match */
#define RCR_AM   0x04u   /* Accept Multicast */
#define RCR_AB   0x08u   /* Accept Broadcast */
#define RCR_WRAP 0x80u   /* Ring buffer wrap */

/* RX buffer: 8 KB ring + 16-byte overflow area */
#define ETH_RX_BUF_LEN  8192u
static uint8_t  s_rx_buf[ETH_RX_BUF_LEN + 16u] __attribute__((aligned(4)));
static uint16_t s_cur_rx = 0u;   /* current read offset within s_rx_buf */

/* Driver state */
static volatile uint8_t *s_eth_base = NULL;
static uint32_t s_eth_next_mmio = ETH_PCI_MMIO_BASE;

/* ── Helpers ────────────────────────────────────────────────────────────── */

static uint32_t eth_pci_read32(uint8_t dev, uint8_t reg)  { return *eth_pci_cfg(dev, 0, reg); }
static void     eth_pci_write32(uint8_t dev, uint8_t reg, uint32_t v) { *eth_pci_cfg(dev, 0, reg) = v; }

static uint32_t eth_alloc_bar(uint8_t dev, uint8_t bar_num)
{
    uint8_t  bar_reg  = (uint8_t)(PCI_CFG_BAR0 + bar_num * 4u);
    eth_pci_write32(dev, bar_reg, 0xFFFFFFFFul);
    uint32_t size_mask = eth_pci_read32(dev, bar_reg);
    if (size_mask == 0 || size_mask == 0xFFFFFFFFul) return 0u;
    uint8_t  is_io = (uint8_t)(size_mask & 0x1u);
    if (is_io) return 0u;   /* RTL8139 BAR0 is I/O (unused); skip it */
    uint32_t align = ~(size_mask | 0xFu);
    uint32_t size  = align + 1u;
    s_eth_next_mmio = (s_eth_next_mmio + size - 1u) & ~(size - 1u);
    uint32_t addr = s_eth_next_mmio;
    eth_pci_write32(dev, bar_reg, addr);
    s_eth_next_mmio += size;
    return addr;
}

static inline uint8_t  rtl_r8(uint8_t r)         { return s_eth_base[r]; }
static inline void     rtl_w8(uint8_t r, uint8_t v)  { s_eth_base[r] = v; }
static inline uint16_t rtl_r16(uint8_t r) {
    return (uint16_t)s_eth_base[r] | ((uint16_t)s_eth_base[r+1u] << 8u);
}
static inline void rtl_w16(uint8_t r, uint16_t v) {
    s_eth_base[r]    = (uint8_t)(v & 0xFFu);
    s_eth_base[r+1u] = (uint8_t)(v >> 8u);
}
static inline void rtl_w32(uint8_t r, uint32_t v) {
    s_eth_base[r]    = (uint8_t)(v        & 0xFFu);
    s_eth_base[r+1u] = (uint8_t)((v>> 8u) & 0xFFu);
    s_eth_base[r+2u] = (uint8_t)((v>>16u) & 0xFFu);
    s_eth_base[r+3u] = (uint8_t)((v>>24u) & 0xFFu);
}

static void spin_ms(uint32_t ms)
{
    volatile uint32_t n = ms * 10000u;
    while (n--) {}
}

/* ── Public API ─────────────────────────────────────────────────────────── */

Std_ReturnType Eth_Init(void)
{
    /* ── 1. Scan PCI ECAM bus 0 for RTL8139 ───────────────────────────── */
    uint8_t found_dev = 0, found = 0;
    for (uint8_t dev = 0; dev < 32u; dev++) {
        uint32_t id  = eth_pci_read32(dev, PCI_CFG_VENDOR);
        uint16_t vid = (uint16_t)(id & 0xFFFFu);
        uint16_t did = (uint16_t)(id >> 16);
        if (vid == RTL_VID && did == RTL_DID) {
            found_dev = dev;
            found = 1;
            break;
        }
    }
    if (!found) return ETH_E_NOT_OK;

    /* ── 2. Assign BARs (BAR0=I/O, BAR1=memory 256 bytes) ─────────────── */
    eth_alloc_bar(found_dev, 0);                             /* BAR0: I/O, unused */
    uint32_t mmio_addr = eth_alloc_bar(found_dev, 1);        /* BAR1: MMIO regs */
    if (mmio_addr == 0u) return ETH_E_NOT_OK;

    uint32_t cmd = eth_pci_read32(found_dev, PCI_CFG_COMMAND);
    eth_pci_write32(found_dev, PCI_CFG_COMMAND, cmd | PCI_CMD_MEM_EN | PCI_CMD_BUS_MAST);

    s_eth_base = (volatile uint8_t *)mmio_addr;

    /* ── 3. Reset RTL8139 ─────────────────────────────────────────────── */
    rtl_w8(RTL_CMD, CMD_RST);
    uint32_t timeout = 100000u;
    while ((rtl_r8(RTL_CMD) & CMD_RST) && --timeout) {}
    if (!timeout) return ETH_E_NOT_OK;

    /* ── 4. Configure RX ring buffer ──────────────────────────────────── */
    memset(s_rx_buf, 0, sizeof(s_rx_buf));
    s_cur_rx = 0u;

    /* Tell RTL8139 the physical address of our RX ring (virt = phys, no MMU) */
    rtl_w32(RTL_RBSTART, (uint32_t)(uintptr_t)s_rx_buf);

    /* Disable interrupts (polled mode) */
    rtl_w16(RTL_IMR, 0x0000u);
    rtl_w16(RTL_ISR, 0xFFFFu);  /* clear any pending */

    /* Accept all multicast (hash all-ones) */
    for (uint8_t i = 0; i < 8u; i++)
        rtl_w8((uint8_t)(RTL_MAR0 + i), 0xFFu);

    /* RX config: promiscuous (AAP) + multicast (AM) + broadcast (AB) + wrap + 8K ring */
    rtl_w32(RTL_RCR, (uint32_t)(RCR_AAP | RCR_APM | RCR_AM | RCR_AB | RCR_WRAP));

    /* Init CAPR to -16 (hardware starts writing from offset 0) */
    rtl_w16(RTL_CAPR, (uint16_t)(0u - 16u));

    /* Enable RX */
    rtl_w8(RTL_CMD, CMD_RE);
    spin_ms(1);

    return ETH_E_OK;
}

uint8_t Eth_IsAvailable(void)
{
    return (s_eth_base != NULL) ? 1u : 0u;
}

Std_ReturnType Eth_Receive(uint8_t *buf, uint16_t *len, uint16_t max_len)
{
    if (s_eth_base == NULL || buf == NULL || len == NULL)
        return ETH_E_NOT_OK;

    /* Compare hardware write position (CBR) to our read position */
    uint16_t cbr      = rtl_r16(RTL_CBR);
    uint16_t read_pos = (uint16_t)(s_cur_rx % ETH_RX_BUF_LEN);
    if (cbr == read_pos)
        return ETH_E_NO_DATA;

    /* Read packet header from ring (little-endian) */
    uint16_t pkt_status = (uint16_t)s_rx_buf[s_cur_rx]
                        | ((uint16_t)s_rx_buf[s_cur_rx + 1u] << 8u);
    uint16_t pkt_len    = (uint16_t)s_rx_buf[s_cur_rx + 2u]
                        | ((uint16_t)s_rx_buf[s_cur_rx + 3u] << 8u);

    /* Validate */
    if (!(pkt_status & 0x0001u) || pkt_len < 4u || pkt_len > 1522u) {
        /* Bad frame — advance past it and return no data */
        s_cur_rx = (uint16_t)((s_cur_rx + pkt_len + 4u + 3u) & ~3u);
        s_cur_rx %= ETH_RX_BUF_LEN;
        rtl_w16(RTL_CAPR, (uint16_t)(s_cur_rx - 16u));
        return ETH_E_NO_DATA;
    }

    /* Copy frame data (strip 4-byte FCS from pkt_len) */
    uint16_t data_len = pkt_len - 4u;
    if (data_len > max_len) data_len = max_len;
    *len = data_len;

    /* Handle ring buffer wrap: data starts at s_cur_rx + 4 */
    uint16_t data_offset = (uint16_t)(s_cur_rx + 4u);
    uint16_t first_chunk = (data_offset + data_len <= ETH_RX_BUF_LEN)
                           ? data_len
                           : (uint16_t)(ETH_RX_BUF_LEN - data_offset);
    memcpy(buf, s_rx_buf + data_offset, first_chunk);
    if (first_chunk < data_len)
        memcpy(buf + first_chunk, s_rx_buf, data_len - first_chunk);

    /* Advance read pointer (DWORD aligned) */
    s_cur_rx = (uint16_t)((s_cur_rx + pkt_len + 4u + 3u) & ~3u);
    s_cur_rx %= ETH_RX_BUF_LEN;
    rtl_w16(RTL_CAPR, (uint16_t)(s_cur_rx - 16u));

    return ETH_E_OK;
}
