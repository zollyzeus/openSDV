/*
 * Can_Mcal.c — Bare-metal SJA1000 CAN driver for QEMU kvaser_pci.
 *
 * Compile-time machine selection:
 *   (default)                QEMU arm virt — PCIe ECAM (0x3f000000), MMIO 0x10000000
 *   -DCAN_MACHINE_VERSATILEPB  QEMU versatilepb — VPB one-hot config (0x41000000), MMIO 0x44000000
 *
 * SJA1000 PeliCAN register map (all 8-bit, byte-addressed via BAR1 MMIO):
 *   0x00 MOD   Mode Register     (bit0=RM reset, bit2=LOM listen-only)
 *   0x01 CMR   Command Register  (bit0=TR transmit, bit2=RRB release RX buffer)
 *   0x02 SR    Status Register   (bit0=RBS RX buf not empty, bit2=TBS TX buf free)
 *   0x04 IER   Interrupt Enable
 *   0x06 BTR0  Bus Timing 0
 *   0x07 BTR1  Bus Timing 1
 *   0x08 OCR   Output Control
 *   0x1F CDR   Clock Divider (bit7=CANMODE PeliCAN, bit6=CBP)
 *   In reset mode (reading/writing 0x10-0x17):
 *     0x10-0x13 ACR0-3  Acceptance Code Registers
 *     0x14-0x17 AMR0-3  Acceptance Mask Registers
 *   In operating mode (same addresses serve dual purpose):
 *     READ  → RX FIFO content:  0x10 RXFI, 0x11-0x12 ID, 0x13-0x1A data (standard)
 *     WRITE → TX buffer:        0x10 TXFI, 0x11-0x12 ID, 0x13-0x1A data (standard)
 *   Extended frames: ID in 0x11-0x14, data in 0x15-0x1C
 */

#include "Can_Mcal.h"
#include <stddef.h>

/* ── PCI host controller config (compile-time selection) ──────────────── */
#ifdef CAN_MACHINE_VERSATILEPB
/*
 * VersatilePB VPB PCI type-0 config space:
 *   pci-vpb-config base: 0x42000000; device n selects bit (11+n) of the offset.
 *   16MB region (0x42000000-0x42FFFFFF) → safe device range 0-12 (bit 11 to 23).
 *   Force kvaser_pci to addr=1 in QEMU so it lands at slot 1 (bit 12 = 0x42001000).
 *   I/O window base: 0x43000000 (CPU) → PCI I/O 0x00000000.
 */
#define PCI_CFG_BASE    0x42000000UL
#define PCI_MMIO_BASE   0x44000000UL
#define PCI_IO_BASE     0x43000000UL
#define PCI_SCAN_MAX    13u

static inline volatile uint32_t *pci_cfg_addr(uint8_t dev, uint8_t fn, uint8_t reg)
{
    return (volatile uint32_t *)(PCI_CFG_BASE |
            ((uint32_t)1u << (11u + (uint32_t)dev)) |
            ((uint32_t)fn  << 8u) |
            (reg & 0xFCu));
}
#else
/*
 * QEMU arm virt PCIe ECAM:
 *   BASE 0x3f000000; bus<<20 | dev<<15 | fn<<12 | reg.
 *   I/O window base: 0x3eff0000 (CPU) → PCI I/O 0x00000000.
 */
#define PCI_MMIO_BASE   0x10000000UL
#define PCI_IO_BASE     0x3eff0000UL
#define PCI_SCAN_MAX    32u

static inline volatile uint32_t *pci_cfg_addr(uint8_t dev, uint8_t fn, uint8_t reg)
{
    return (volatile uint32_t *)(0x3f000000UL +
            ((uint32_t)dev << 15u) +
            ((uint32_t)fn  << 12u) +
            ((uint32_t)reg & 0xFFCu));
}
#endif

/* PCI config space register offsets */
#define PCI_CFG_VENDOR    0x00u
#define PCI_CFG_COMMAND   0x04u
#define PCI_CFG_BAR0      0x10u
#define PCI_CMD_IO_EN     0x0001u
#define PCI_CMD_MEM_EN    0x0002u
#define PCI_CMD_BUS_MAST  0x0004u

/* Kvaser PCICANx PCI IDs (two hardware revisions emulated by QEMU) */
#define KVASER_VID1  0x10e8u
#define KVASER_DID1  0x8406u
#define KVASER_VID2  0x1a07u
#define KVASER_DID2  0x0008u

/* ── SJA1000 PeliCAN register offsets (byte-addressed MMIO) ──────────── */
#define SJA_MOD    0x00u
#define SJA_CMR    0x01u
#define SJA_SR     0x02u
#define SJA_IER    0x04u
#define SJA_BTR0   0x06u
#define SJA_BTR1   0x07u
#define SJA_OCR    0x08u
#define SJA_CDR    0x1Fu
/* Filter registers (reset mode only) */
#define SJA_ACR0   0x10u
#define SJA_ACR1   0x11u
#define SJA_ACR2   0x12u
#define SJA_ACR3   0x13u
#define SJA_AMR0   0x14u
#define SJA_AMR1   0x15u
#define SJA_AMR2   0x16u
#define SJA_AMR3   0x17u
/* RX FIFO (read in operating mode) */
#define SJA_RXFI       0x10u
#define SJA_RXID0      0x11u
#define SJA_RXID1      0x12u
#define SJA_RXID2      0x13u
#define SJA_RXID3      0x14u
#define SJA_RXDAT      0x13u      /* standard frame data start */
#define SJA_RXDAT_EXT  0x15u      /* extended frame data start */
/* TX buffer (write in operating mode, same addresses as RX FIFO) */
#define SJA_TXFI       0x10u
#define SJA_TXID0      0x11u
#define SJA_TXID1      0x12u
#define SJA_TXID2      0x13u
#define SJA_TXID3      0x14u
#define SJA_TXDAT      0x13u      /* standard frame data start */
#define SJA_TXDAT_EXT  0x15u      /* extended frame data start */

/* MOD bits */
#define MOD_RM   0x01u    /* Reset Mode */
#define MOD_LOM  0x04u    /* Listen-Only Mode */

/* CMR bits */
#define CMR_TR   0x01u    /* Transmit Request */
#define CMR_RRB  0x04u    /* Release Receive Buffer */
#define CMR_CDO  0x08u    /* Clear Data Overrun */

/* SR bits */
#define SR_RBS  0x01u     /* RX Buffer Status (1 = frame waiting) */
#define SR_DOS  0x02u     /* Data Overrun Status */
#define SR_TBS  0x04u     /* TX Buffer Status (1 = buffer free) */

/* CDR bits */
#define CDR_PELICAN 0x80u
#define CDR_CBP     0x40u

/* ── Driver state ─────────────────────────────────────────────────────── */
static volatile uint8_t *s_sja_base  = NULL;
static uint32_t          s_next_mmio = PCI_MMIO_BASE;
static uint32_t          s_next_io   = 0x1000u;   /* PCI I/O address allocator */
static uint8_t           s_mode      = (uint8_t)CAN_MODE_LISTEN_ONLY;

/* ── Internal helpers ─────────────────────────────────────────────────── */

static uint32_t pci_read32(uint8_t dev, uint8_t fn, uint8_t reg)
{
    return *pci_cfg_addr(dev, fn, reg);
}

static void pci_write32(uint8_t dev, uint8_t fn, uint8_t reg, uint32_t val)
{
    *pci_cfg_addr(dev, fn, reg) = val;
}

static uint32_t pci_alloc_bar(uint8_t dev, uint8_t fn, uint8_t bar_num)
{
    uint8_t bar_reg = (uint8_t)(PCI_CFG_BAR0 + bar_num * 4u);
    pci_write32(dev, fn, bar_reg, 0xFFFFFFFFul);
    uint32_t size_mask = pci_read32(dev, fn, bar_reg);
    if (size_mask == 0 || size_mask == 0xFFFFFFFFul)
        return 0u;
    uint8_t is_io = (uint8_t)(size_mask & 0x1u);
    /* Size = -(mask & ~type_bits): PCI BAR size encoding */
    uint32_t type_mask = is_io ? 0x3u : 0xFu;
    uint32_t clean     = size_mask & ~type_mask;
    uint32_t size      = (~clean) + 1u;
    if (size == 0u) return 0u;

    if (is_io) {
        /* I/O BAR: allocate from PCI I/O address space, access via I/O window.
         * PCI_IO_BASE: versatilepb=0x43000000, arm virt=0x3eff0000 (highmem=off) */
        s_next_io = (s_next_io + size - 1u) & ~(size - 1u);
        uint32_t io_addr = s_next_io;
        pci_write32(dev, fn, bar_reg, io_addr | 0x1u);
        s_next_io += size;
        return PCI_IO_BASE + io_addr;   /* CPU-side access address */
    }
    /* MMIO BAR */
    s_next_mmio = (s_next_mmio + size - 1u) & ~(size - 1u);
    uint32_t addr = s_next_mmio;
    pci_write32(dev, fn, bar_reg, addr);
    s_next_mmio += size;
    return addr;
}

static void sja_write(uint8_t reg, uint8_t val) { s_sja_base[reg] = val; }
static uint8_t sja_read(uint8_t reg)             { return s_sja_base[reg]; }

static void spin_us(uint32_t us)
{
    volatile uint32_t n = us * 10u;
    while (n--) {}
}

/* ── Public API ───────────────────────────────────────────────────────── */

Std_ReturnType Can_Init(Can_ModeType mode)
{
#if 0 /* arm virt shortcut removed — highmem=off makes ECAM accessible at 0x3f000000 */
#ifndef CAN_MACHINE_VERSATILEPB
    /*
     * QEMU arm virt: ECAM at 0x3f000000.  BAR size probes (write 0xFFFFFFFF)
     * cause GPEX to reject mapping a device at I/O address 0xFFFFFFFF →
     * AXI Slave Error → ARM data abort.  Skip the probe; write the target
     * I/O port address directly (QEMU maps SJA1000 immediately on the write).
     * kvaser_pci: device 1 on arm virt; BAR1 is SJA1000, 128-byte I/O type.
     * PCI I/O window: 0x3eff0000 → SJA1000 at 0x3eff0000 (port 0x0000).
     */
    {
        uint8_t av_dev = 0u, av_found = 0u;
        for (uint8_t dev = 0u; dev < PCI_SCAN_MAX; dev++) {
            uint32_t id  = pci_read32(dev, 0u, PCI_CFG_VENDOR);
            uint16_t vid = (uint16_t)(id & 0xFFFFu);
            uint16_t did = (uint16_t)(id >> 16u);
            if ((vid == KVASER_VID1 && did == KVASER_DID1) ||
                (vid == KVASER_VID2 && did == KVASER_DID2)) {
                av_dev   = dev;
                av_found = 1u;
                break;
            }
        }
        if (av_found) {
            /* BAR1 reg = PCI_CFG_BAR0 + 4; value 0x1 = I/O type, port 0x0000 */
            pci_write32(av_dev, 0u, (uint8_t)(PCI_CFG_BAR0 + 4u), 0x00000001ul);
            uint32_t avcmd = pci_read32(av_dev, 0u, PCI_CFG_COMMAND);
            pci_write32(av_dev, 0u, PCI_CFG_COMMAND,
                        avcmd | PCI_CMD_IO_EN | PCI_CMD_BUS_MAST);
        }
        /* SJA1000 regs at PCI I/O port 0x0000 → CPU physical 0x3eff0000 */
        s_sja_base = (volatile uint8_t *)PCI_IO_BASE;
        s_mode     = (uint8_t)mode;
    }

    /* ── 3. Init SJA1000 in PeliCAN mode (arm virt) ──────────────────── */
    sja_write(SJA_MOD, MOD_RM);
    spin_us(10u);
    sja_write(SJA_CDR, CDR_PELICAN | CDR_CBP);
    sja_write(SJA_BTR0, 0x00u);
    sja_write(SJA_BTR1, 0x1Cu);
    sja_write(SJA_OCR,  0x1Au);
    sja_write(SJA_ACR0, 0x00u); sja_write(SJA_ACR1, 0x00u);
    sja_write(SJA_ACR2, 0x00u); sja_write(SJA_ACR3, 0x00u);
    sja_write(SJA_AMR0, 0xFFu); sja_write(SJA_AMR1, 0xFFu);
    sja_write(SJA_AMR2, 0xFFu); sja_write(SJA_AMR3, 0xFFu);
    sja_write(SJA_IER, 0x00u);
    sja_write(SJA_MOD, (mode == CAN_MODE_LISTEN_ONLY) ? MOD_LOM : 0x00u);
    spin_us(10u);
    return CAN_E_OK;
#endif
#endif /* end of removed shortcut */

    /* ── 1. Scan PCI bus 0 for a Kvaser PCICANx device ───────────────── */
    uint8_t found_dev = 0, found = 0;
    for (uint8_t dev = 0; dev < PCI_SCAN_MAX; dev++) {
        uint32_t id  = pci_read32(dev, 0, PCI_CFG_VENDOR);
        uint16_t vid = (uint16_t)(id & 0xFFFFu);
        uint16_t did = (uint16_t)(id >> 16);
        if ((vid == KVASER_VID1 && did == KVASER_DID1) ||
            (vid == KVASER_VID2 && did == KVASER_DID2)) {
            found_dev = dev;
            found = 1;
            break;
        }
    }
    if (!found)
        return CAN_E_NOT_OK;

    /* ── 2. Assign BARs (BAR0=S5920, BAR1=SJA1000, BAR2=Xilinx FPGA) ── */
    pci_alloc_bar(found_dev, 0, 0);                        /* BAR0: S5920 ctrl, unused */
    uint32_t sja_addr = pci_alloc_bar(found_dev, 0, 1);    /* BAR1: SJA1000 regs */
    pci_alloc_bar(found_dev, 0, 2);                        /* BAR2: Xilinx, unused */

    if (sja_addr == 0u)
        return CAN_E_NOT_OK;

    uint32_t cmd = pci_read32(found_dev, 0, PCI_CFG_COMMAND);
    pci_write32(found_dev, 0, PCI_CFG_COMMAND,
                cmd | PCI_CMD_IO_EN | PCI_CMD_MEM_EN | PCI_CMD_BUS_MAST);

    s_sja_base = (volatile uint8_t *)sja_addr;
    s_mode     = (uint8_t)mode;

    /* ── 3. Init SJA1000 in PeliCAN mode ─────────────────────────────── */
    sja_write(SJA_MOD, MOD_RM);
    spin_us(10);

    sja_write(SJA_CDR, CDR_PELICAN | CDR_CBP);
    sja_write(SJA_BTR0, 0x00u);
    sja_write(SJA_BTR1, 0x1Cu);
    sja_write(SJA_OCR,  0x1Au);

    /* Acceptance filter: accept all frames */
    sja_write(SJA_ACR0, 0x00u); sja_write(SJA_ACR1, 0x00u);
    sja_write(SJA_ACR2, 0x00u); sja_write(SJA_ACR3, 0x00u);
    sja_write(SJA_AMR0, 0xFFu); sja_write(SJA_AMR1, 0xFFu);
    sja_write(SJA_AMR2, 0xFFu); sja_write(SJA_AMR3, 0xFFu);

    sja_write(SJA_IER, 0x00u);  /* polled mode — no interrupts */

    /* Exit reset: LOM for receive-only, 0 for normal (TX+RX) */
    sja_write(SJA_MOD, (mode == CAN_MODE_LISTEN_ONLY) ? MOD_LOM : 0x00u);
    spin_us(10);

    return CAN_E_OK;
}

uint8_t Can_IsAvailable(void)
{
    return (s_sja_base != NULL) ? 1u : 0u;
}

Std_ReturnType Can_Receive(CanFrameType *frame)
{
    if (s_sja_base == NULL || frame == NULL)
        return CAN_E_NOT_OK;

    uint8_t sr = sja_read(SJA_SR);
    if (sr & SR_DOS)
        sja_write(SJA_CMR, CMR_CDO);
    if (!(sr & SR_RBS))
        return CAN_E_NO_DATA;

    uint8_t rxfi     = sja_read(SJA_RXFI);
    frame->dlc       = rxfi & 0x0Fu;
    frame->extended  = (rxfi >> 7) & 0x01u;
    uint8_t rtr      = (rxfi >> 6) & 0x01u;

    if (frame->dlc > CAN_MAX_DLC)
        frame->dlc = CAN_MAX_DLC;

    if (!frame->extended) {
        uint8_t id0  = sja_read(SJA_RXID0);
        uint8_t id1  = sja_read(SJA_RXID1);
        frame->id = ((uint32_t)id0 << 3) | ((uint32_t)(id1 >> 5) & 0x07u);
        if (!rtr)
            for (uint8_t i = 0; i < frame->dlc; i++)
                frame->data[i] = sja_read((uint8_t)(SJA_RXDAT + i));
    } else {
        uint8_t id0 = sja_read(SJA_RXID0), id1 = sja_read(SJA_RXID1);
        uint8_t id2 = sja_read(SJA_RXID2), id3 = sja_read(SJA_RXID3);
        frame->id = ((uint32_t)id0 << 21) | ((uint32_t)id1 << 13) |
                    ((uint32_t)id2 <<  5) | ((uint32_t)(id3 >> 3) & 0x1Fu);
        if (!rtr)
            for (uint8_t i = 0; i < frame->dlc; i++)
                frame->data[i] = sja_read((uint8_t)(SJA_RXDAT_EXT + i));
    }

    sja_write(SJA_CMR, CMR_RRB);
    return CAN_E_OK;
}

Std_ReturnType Can_Transmit(const CanFrameType *frame)
{
    if (s_sja_base == NULL || frame == NULL)
        return CAN_E_NOT_OK;
    if (s_mode == (uint8_t)CAN_MODE_LISTEN_ONLY)
        return CAN_E_NOT_OK;

    /* Wait for TX buffer to become free */
    uint32_t timeout = 10000u;
    while (!(sja_read(SJA_SR) & SR_TBS) && --timeout) {}
    if (!timeout)
        return CAN_E_NOT_OK;

    uint8_t dlc  = (frame->dlc > CAN_MAX_DLC) ? CAN_MAX_DLC : frame->dlc;
    uint8_t txfi = dlc & 0x0Fu;
    if (frame->extended) txfi |= 0x80u;
    sja_write(SJA_TXFI, txfi);

    if (!frame->extended) {
        /* Standard 11-bit ID: ID[10:3] in byte 0, ID[2:0] in bits 7:5 of byte 1 */
        sja_write(SJA_TXID0, (uint8_t)(frame->id >> 3));
        sja_write(SJA_TXID1, (uint8_t)(frame->id << 5));
        for (uint8_t i = 0; i < dlc; i++)
            sja_write((uint8_t)(SJA_TXDAT + i), frame->data[i]);
    } else {
        /* Extended 29-bit ID: bytes 0-3, then data */
        sja_write(SJA_TXID0, (uint8_t)(frame->id >> 21));
        sja_write(SJA_TXID1, (uint8_t)(frame->id >> 13));
        sja_write(SJA_TXID2, (uint8_t)(frame->id >>  5));
        sja_write(SJA_TXID3, (uint8_t)(frame->id <<  3));
        for (uint8_t i = 0; i < dlc; i++)
            sja_write((uint8_t)(SJA_TXDAT_EXT + i), frame->data[i]);
    }

    sja_write(SJA_CMR, CMR_TR);
    return CAN_E_OK;
}
