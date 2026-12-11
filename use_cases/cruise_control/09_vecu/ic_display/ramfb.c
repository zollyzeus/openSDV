#include "ramfb.h"
#include <string.h>

/*
 * fw_cfg MMIO on QEMU ARM virt (0x09020000):
 *   +0x0 : data register   (uint8, read byte-by-byte; write removed since QEMU v2.4)
 *   +0x8 : selector port   (uint16, DEVICE_BIG_ENDIAN — byte-swap before write)
 *   +0x10: DMA high addr   (uint32, DEVICE_BIG_ENDIAN — byte-swap before write)
 *   +0x14: DMA low addr    (uint32, DEVICE_BIG_ENDIAN — triggers DMA on write)
 *
 * To write data to a fw_cfg entry we MUST use the DMA interface.
 * The byte-write path (fw_cfg_write) is a no-op since QEMU v2.4.
 */
#define FWCFG_BASE     0x09020000UL
#define FWCFG_DATA     (*(volatile uint8_t  *)(FWCFG_BASE + 0x0))
#define FWCFG_DMA_HI   (*(volatile uint32_t *)(FWCFG_BASE + 0x10))
#define FWCFG_DMA_LO   (*(volatile uint32_t *)(FWCFG_BASE + 0x14))

#define FW_CFG_FILE_DIR     0x0019u
#define FW_CFG_DMA_SELECT   0x08u
#define FW_CFG_DMA_WRITE    0x10u

/*
 * fw_cfg selector: DEVICE_BIG_ENDIAN, requires 2-byte write.
 * Write bswap16(key) so the bytes land big-endian in memory.
 */
static inline void fwcfg_set_key(uint16_t key)
{
    volatile uint16_t *sel = (volatile uint16_t *)(FWCFG_BASE + 0x8);
    *sel = (uint16_t)((key >> 8) | (uint16_t)((key & 0xFF) << 8));
}

static void fwcfg_read_bytes(void *buf, uint32_t len)
{
    uint8_t *p = (uint8_t *)buf;
    for (uint32_t i = 0; i < len; i++)
        p[i] = FWCFG_DATA;
}

/* ---- helpers ---- */

static void put_be32(uint8_t *out, uint32_t v)
{
    out[0] = (uint8_t)(v >> 24); out[1] = (uint8_t)(v >> 16);
    out[2] = (uint8_t)(v >>  8); out[3] = (uint8_t)(v      );
}

static void put_be64(uint8_t *out, uint64_t v)
{
    put_be32(out,     (uint32_t)(v >> 32));
    put_be32(out + 4, (uint32_t)(v      ));
}

static uint32_t get_be32(const uint8_t *b)
{
    return ((uint32_t)b[0] << 24) | ((uint32_t)b[1] << 16) |
           ((uint32_t)b[2] <<  8) |  (uint32_t)b[3];
}

static uint16_t get_be16(const uint8_t *b)
{
    return (uint16_t)(((uint16_t)b[0] << 8) | b[1]);
}

static uint32_t bswap32(uint32_t v)
{
    return ((v & 0xFFu)       << 24) | ((v & 0xFF00u)     <<  8) |
           ((v & 0xFF0000u)   >>  8) | ((v & 0xFF000000u) >> 24);
}

/* ---- file directory scan ---- */

typedef struct {
    uint8_t  size[4];
    uint8_t  select[2];
    uint8_t  reserved[2];
    char     name[56];
} FwCfgDirEntry;  /* 64 bytes, big-endian fields */

static uint16_t find_ramfb_key(void)
{
    fwcfg_set_key(FW_CFG_FILE_DIR);

    uint8_t cnt_buf[4];
    fwcfg_read_bytes(cnt_buf, 4);
    uint32_t count = get_be32(cnt_buf);

    if (count > 256) return 0;   /* sanity: cap at 256 entries */

    for (uint32_t i = 0; i < count; i++) {
        FwCfgDirEntry e;
        fwcfg_read_bytes(&e, sizeof(e));
        if (strncmp(e.name, "etc/ramfb", 9) == 0)
            return get_be16(e.select);
    }
    return 0;
}

/* ---- DMA write of ramfb config ---- */

/* ramfb config: 28 bytes, all big-endian (QemuRamfbCfg layout) */
typedef struct {
    uint8_t addr[8];
    uint8_t fourcc[4];
    uint8_t flags[4];
    uint8_t width[4];
    uint8_t height[4];
    uint8_t stride[4];
} RamfbCfg;  /* 28 bytes */

/* fw_cfg DMA access descriptor: 16 bytes, all big-endian */
typedef struct {
    uint8_t control[4];   /* (key<<16) | SELECT | WRITE */
    uint8_t length[4];    /* bytes to transfer */
    uint8_t address[8];   /* guest physical address of source data */
} FwCfgDmaAccess;  /* 16 bytes */

/*
 * Static storage in BSS — physical address equals virtual (no MMU).
 * The DMA engine reads these by physical address.
 */
static RamfbCfg     s_ramfb_cfg;
static FwCfgDmaAccess s_dma_access;

/*
 * DMA register: DEVICE_BIG_ENDIAN, 32-bit writes only.
 * To have QEMU receive value V, write bswap32(V) from ARM LE.
 */
static void fwcfg_dma_trigger(uintptr_t dma_struct_phys)
{
    uint32_t hi = (uint32_t)((uint64_t)dma_struct_phys >> 32);
    uint32_t lo = (uint32_t)dma_struct_phys;

    FWCFG_DMA_HI = bswap32(hi);   /* upper half (may be 0 for 32-bit address) */
    FWCFG_DMA_LO = bswap32(lo);   /* lower half — triggers DMA transfer */
}

void ramfb_init(uintptr_t fb_phys, uint32_t width, uint32_t height)
{
    uint16_t key = find_ramfb_key();
    if (!key) return;

    /* Build the ramfb config (DRM_FORMAT_XRGB8888 = fourcc_code('X','R','2','4') = 0x34325258) */
    put_be64(s_ramfb_cfg.addr,   (uint64_t)fb_phys);
    put_be32(s_ramfb_cfg.fourcc, 0x34325258u);
    put_be32(s_ramfb_cfg.flags,  0u);
    put_be32(s_ramfb_cfg.width,  width);
    put_be32(s_ramfb_cfg.height, height);
    put_be32(s_ramfb_cfg.stride, width * 4u);

    /* Build the DMA descriptor: select+write in one operation */
    uint32_t ctrl = ((uint32_t)key << 16) | FW_CFG_DMA_SELECT | FW_CFG_DMA_WRITE;
    put_be32(s_dma_access.control, ctrl);
    put_be32(s_dma_access.length,  sizeof(s_ramfb_cfg));
    put_be64(s_dma_access.address, (uint64_t)(uintptr_t)&s_ramfb_cfg);

    /* Trigger DMA: tell QEMU the physical address of the descriptor */
    fwcfg_dma_trigger((uintptr_t)&s_dma_access);
}
