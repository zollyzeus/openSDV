#pragma once
/*
 * openHMI canvas: a backend-agnostic XRGB8888 pixel surface.
 *
 * A Canvas is just {width, height, pixels}: a flat row-major XRGB8888 buffer and its dimensions.
 * Every drawing primitive and widget in this library operates on a Canvas*, never on a specific
 * display controller's registers or memory layout directly.
 *
 *   backend_ram     — a plain RAM buffer at a fixed address with no display-controller
 *                      programming at all. Used with QEMU's ramfb device on arm virt.
 *   backend_ramfb   — QEMU's generic `ramfb` device (any machine with fw_cfg, e.g. `-M virt`):
 *                      writes a RAMFBCfg block through fw_cfg so QEMU scans out guest RAM
 *                      directly at DRM_FORMAT_XRGB8888.
 */
#include <stdint.h>

typedef uint32_t HmiPixel;  /* XRGB8888: bits[23:16]=R, bits[15:8]=G, bits[7:0]=B */

typedef struct {
    int width;
    int height;
    HmiPixel *pixels;   /* row-major, width*height entries, owned by the backend that created it */
} HmiCanvas;

/* Pack 8-bit R,G,B into XRGB8888 (DRM_FORMAT_XRGB8888, used by QEMU ramfb). */
#define HMI_RGB565(r, g, b) \
    ((HmiPixel)(((uint32_t)(r) << 16) | ((uint32_t)(g) << 8) | (uint32_t)(b)))

/* Automotive dark theme — the palette used across this project's HMI targets. */
#define HMI_COL_BG        HMI_RGB565( 10,  15,  25)
#define HMI_COL_PANEL     HMI_RGB565( 18,  26,  40)
#define HMI_COL_BORDER    HMI_RGB565( 35,  55,  80)
#define HMI_COL_TRACK     HMI_RGB565( 30,  48,  70)
#define HMI_COL_WHITE     HMI_RGB565(220, 230, 245)
#define HMI_COL_GREY      HMI_RGB565( 80, 100, 120)
#define HMI_COL_INACTIVE  HMI_RGB565( 60,  80, 100)
#define HMI_COL_ACTIVE    HMI_RGB565(  0, 190, 240)
#define HMI_COL_OVERRIDE  HMI_RGB565(230, 160,   0)
#define HMI_COL_FAULT     HMI_RGB565(230,  50,  50)
#define HMI_COL_RESUME    HMI_RGB565(  0, 220, 200)
#define HMI_COL_ACCENT    HMI_RGB565(  0, 210, 100)
#define HMI_COL_NEEDLE    HMI_RGB565(240,  60,  60)
#define HMI_COL_WARN      HMI_RGB565(230,  40,  40)
#define HMI_COL_TITLE     HMI_RGB565( 80, 180, 240)

/* PyQtClusterDemo warm-grey light theme (exact color values from workshop3_1.py) */
#define HMI_COL_PYQT_BG     HMI_RGB565(225, 225, 225)  /* background grey                  */
#define HMI_COL_PYQT_TEXT   HMI_RGB565( 71,  71,  63)  /* #47473F  dark warm-grey text      */
#define HMI_COL_PYQT_MUTED  HMI_RGB565(148, 120,  77)  /* #94784D  street/artist warm brown */
#define HMI_COL_PYQT_GREEN  HMI_RGB565(118, 176,  71)  /* #76B047  range bar fill           */
#define HMI_COL_PYQT_TRACK  HMI_RGB565(211, 215, 210)  /* #D3D7D2  bar track / seg-off      */
#define HMI_COL_PYQT_RING   HMI_RGB565(200, 200, 198)  /* gauge ring track on grey bg       */
#define HMI_COL_PYQT_NEEDLE HMI_RGB565(200,  40,  40)  /* gauge needle (red on light bg)    */
#define HMI_COL_PYQT_CARD        HMI_RGB565(234, 234, 231)  /* subtle card fill, just lighter than bg */
#define HMI_COL_PYQT_CARD_BORDER HMI_RGB565(195, 195, 190)  /* card hairline border              */

/* ISO 2575:2021 mandatory telltale severity colors — exact specification values.
 * Red   #FF2020 = stop / danger.  Amber #FFA500 = caution / act soon.
 * Green #00C040 = system active / normal.  Blue #4080FF = info / headlamp state. */
#define HMI_COL_ISO_RED     HMI_RGB565(255,  32,  32)  /* #FF2020 — stop immediately          */
#define HMI_COL_ISO_AMBER   HMI_RGB565(255, 165,   0)  /* #FFA500 — caution, act soon         */
#define HMI_COL_ISO_GREEN   HMI_RGB565(  0, 192,  64)  /* #00C040 — system active / good      */
#define HMI_COL_ISO_BLUE    HMI_RGB565( 64, 128, 255)  /* #4080FF — info / headlamp state     */
#define HMI_COL_ISO_WHITE   HMI_RGB565(255, 255, 255)  /* #FFFFFF — informational only        */

/* Evolved-mode (dark) palette — Maserati Corsa / sporty night theme */
#define HMI_COL_EVO_BG      HMI_RGB565( 13,  13,  13)  /* #0D0D0D — deep black background    */
#define HMI_COL_EVO_TEXT    HMI_RGB565(255, 255, 255)  /* #FFFFFF — white primary text        */
#define HMI_COL_EVO_ACCENT  HMI_RGB565(204,  16,  16)  /* #CC1010 — red arc / accent          */
#define HMI_COL_EVO_RING    HMI_RGB565( 42,  42,  42)  /* #2A2A2A — dark gauge ring track     */
#define HMI_COL_EVO_MUTED   HMI_RGB565(128, 128, 128)  /* #808080 — secondary text            */

/* Status bar background (bottom 30 px) — slightly darker than pod background */
#define HMI_COL_STATUS_BG   HMI_RGB565(200, 200, 198)  /* slightly darker than PYQT_BG        */
#define HMI_COL_SEPARATOR   HMI_RGB565(180, 180, 178)  /* pod divider hairline                */

void hmi_set_pixel(HmiCanvas *c, int x, int y, HmiPixel p);
void hmi_fill_rect(HmiCanvas *c, int x, int y, int w, int h, HmiPixel p);
void hmi_fill(HmiCanvas *c, HmiPixel p);
void hmi_draw_line(HmiCanvas *c, int x0, int y0, int x1, int y1, HmiPixel color);
void hmi_draw_dot(HmiCanvas *c, int cx, int cy, int r, HmiPixel color);
