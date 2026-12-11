#include "backend_fbdev.h"
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

HmiFbdev hmi_fbdev_init(const char *path, int width, int height, HmiPixel bg)
{
    HmiFbdev fb;
    memset(&fb, 0, sizeof(fb));

    fb.fd = open(path, O_RDWR);
    if (fb.fd < 0) {
        perror("open fbdev");
        exit(1);
    }

    struct fb_var_screeninfo vinfo;
    struct fb_fix_screeninfo finfo;
    if (ioctl(fb.fd, FBIOGET_VSCREENINFO, &vinfo) < 0 ||
        ioctl(fb.fd, FBIOGET_FSCREENINFO, &finfo) < 0) {
        perror("FBIOGET_*SCREENINFO");
        exit(1);
    }

    fb.fb_xres     = vinfo.xres;
    fb.fb_yres     = vinfo.yres;
    fb.fb_bpp      = vinfo.bits_per_pixel;
    fb.fb_line_len = finfo.line_length;
    fb.r_off = vinfo.red.offset;   fb.r_len = vinfo.red.length;
    fb.g_off = vinfo.green.offset; fb.g_len = vinfo.green.length;
    fb.b_off = vinfo.blue.offset;  fb.b_len = vinfo.blue.length;

    fb.fb_mem_len = (size_t)finfo.line_length * vinfo.yres;
    fb.fb_mem = mmap(NULL, fb.fb_mem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fb.fd, 0);
    if (fb.fb_mem == MAP_FAILED) {
        perror("mmap /dev/fb0");
        exit(1);
    }

    printf("fbdev: fb0 %dx%d %dbpp, primary canvas %dx%d\n",
           fb.fb_xres, fb.fb_yres, fb.fb_bpp, width, height);
    fflush(stdout);

    /* Clear the WHOLE panel (not just the canvas area) once, so any rows
     * below the canvas height (e.g. 720 on a 1080-tall panel) don't keep
     * showing stale content from whatever last wrote the framebuffer. */
    memset(fb.fb_mem, 0, fb.fb_mem_len);

    fb.canvas.width  = width;
    fb.canvas.height = height;
    fb.canvas.pixels = malloc((size_t)width * height * sizeof(HmiPixel));
    for (int i = 0; i < width * height; i++)
        fb.canvas.pixels[i] = bg;

    /* Center the canvas vertically on the panel (equal padding top/bottom)
     * instead of pinning it to row 0. */
    fb.y_off = (fb.fb_yres > height) ? (fb.fb_yres - height) / 2 : 0;

    return fb;
}

static inline uint32_t pack_channel(uint8_t v, int len, int off)
{
    /* Scale an 8-bit channel down to the native field width, then shift into place. */
    uint32_t scaled = (len >= 8) ? v : (v >> (8 - len));
    return scaled << off;
}

void hmi_fbdev_blit(HmiFbdev *fb)
{
    int cw = fb->canvas.width, ch = fb->canvas.height;
    int copy_h = ch < fb->fb_yres ? ch : fb->fb_yres;
    int copy_w = cw < fb->fb_xres ? cw : fb->fb_xres;
    int bytes_per_px = fb->fb_bpp / 8;

    for (int y = 0; y < copy_h; y++) {
        const HmiPixel *src_row = fb->canvas.pixels + (size_t)y * cw;
        uint8_t *dst_row = (uint8_t *)fb->fb_mem + (size_t)(y + fb->y_off) * fb->fb_line_len;
        for (int x = 0; x < copy_w; x++) {
            HmiPixel px = src_row[x];
            /* HmiPixel is XRGB8888: bits[23:16]=R, bits[15:8]=G, bits[7:0]=B.
             * pack_channel places each into the hardware's physical channel
             * position (r_off/g_off/b_off from vinfo), so no manual swap. */
            uint8_t r = (px >> 16) & 0xFF, g = (px >> 8) & 0xFF, b = px & 0xFF;
            uint32_t native = pack_channel(r, fb->r_len, fb->r_off) |
                               pack_channel(g, fb->g_len, fb->g_off) |
                               pack_channel(b, fb->b_len, fb->b_off);
            uint8_t *p = dst_row + (size_t)x * bytes_per_px;
            for (int k = 0; k < bytes_per_px; k++)
                p[k] = (native >> (k * 8)) & 0xFF;
        }
    }
}

void hmi_fbdev_close(HmiFbdev *fb)
{
    if (fb->fb_mem && fb->fb_mem != MAP_FAILED)
        munmap(fb->fb_mem, fb->fb_mem_len);
    if (fb->fd >= 0)
        close(fb->fd);
    free(fb->canvas.pixels);
}
