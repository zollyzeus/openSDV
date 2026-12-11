#include "font_sprites.h"
#include <stdint.h>

#define TKEY 0x00FF00FFu  /* XRGB8888 magenta transparent key */

/* ── Speed digit pixel arrays (injected by font_sprites.S) ─────────────────── */
extern const uint32_t spd_digit_0_pixels[];
extern const uint32_t spd_digit_1_pixels[];
extern const uint32_t spd_digit_2_pixels[];
extern const uint32_t spd_digit_3_pixels[];
extern const uint32_t spd_digit_4_pixels[];
extern const uint32_t spd_digit_5_pixels[];
extern const uint32_t spd_digit_6_pixels[];
extern const uint32_t spd_digit_7_pixels[];
extern const uint32_t spd_digit_8_pixels[];
extern const uint32_t spd_digit_9_pixels[];

const HmiBitmap spd_digit_bitmap[10] = {
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_0_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_1_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_2_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_3_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_4_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_5_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_6_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_7_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_8_pixels, 1, TKEY },
    { SPD_DIGIT_W, SPD_DIGIT_H, (const HmiPixel *)spd_digit_9_pixels, 1, TKEY },
};

/* ── RPM digit pixel arrays ─────────────────────────────────────────────────── */
extern const uint32_t rpm_digit_0_pixels[];
extern const uint32_t rpm_digit_1_pixels[];
extern const uint32_t rpm_digit_2_pixels[];
extern const uint32_t rpm_digit_3_pixels[];
extern const uint32_t rpm_digit_4_pixels[];
extern const uint32_t rpm_digit_5_pixels[];
extern const uint32_t rpm_digit_6_pixels[];
extern const uint32_t rpm_digit_7_pixels[];
extern const uint32_t rpm_digit_8_pixels[];
extern const uint32_t rpm_digit_9_pixels[];

const HmiBitmap rpm_digit_bitmap[10] = {
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_0_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_1_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_2_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_3_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_4_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_5_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_6_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_7_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_8_pixels, 1, TKEY },
    { RPM_DIGIT_W, RPM_DIGIT_H, (const HmiPixel *)rpm_digit_9_pixels, 1, TKEY },
};

/* ── Unit labels ─────────────────────────────────────────────────────────────── */
extern const uint32_t spd_kmh_pixels[];
extern const uint32_t rpm_lbl_pixels[];

const HmiBitmap spd_kmh_bitmap = {
    SPD_KMH_W, SPD_KMH_H, (const HmiPixel *)spd_kmh_pixels, 1, TKEY
};
const HmiBitmap rpm_lbl_bitmap = {
    RPM_LBL_W, RPM_LBL_H, (const HmiPixel *)rpm_lbl_pixels, 1, TKEY
};

/* ── Helper: draw an integer using digit sprites ─────────────────────────────── */
void hmi_draw_int_sprites(HmiCanvas *c, int x, int y,
                           int value, int digits,
                           const HmiBitmap *digit_bmp,
                           int dw, int suppress_lead)
{
    /* Extract each digit, most-significant first */
    int divisor = 1;
    for (int i = 1; i < digits; i++) divisor *= 10;

    int leading = 1;
    for (int i = 0; i < digits; i++, divisor /= 10) {
        int d = (value / divisor) % 10;
        int is_leading_zero = leading && (d == 0) && (i < digits - 1);
        if (is_leading_zero) leading = 1; else leading = 0;

        if (!is_leading_zero || !suppress_lead)
            hmi_draw_bitmap_alpha(c, x + i * dw, y, &digit_bmp[d], 255);
    }
}
