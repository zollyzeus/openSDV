#include "assets_large.h"
#include <stdint.h>

/* Symbols injected by assets_large.S via .incbin. */
extern const uint32_t nav_road_surface_pixels[];
extern const uint32_t nav_vector2_pixels[];
extern const uint32_t nav_vector3_pixels[];
extern const uint32_t nav_vector4_pixels[];
extern const uint32_t nav_vector5_pixels[];
extern const uint32_t nav_guide_pixels[];
extern const uint32_t mini_car_full_pixels[];

/* transparent_key = 0x00FF00FF (XRGB8888 magenta, matches HMI_RGB565(255,0,255)),
 * which is what png_to_raw565.py writes for alpha<128 pixels. */
#define TKEY 0x00FF00FFu

const HmiBitmap nav_road_surface_bitmap = {
    .width = 1060, .height = 675,
    .pixels = (const HmiPixel *)nav_road_surface_pixels,
    .has_transparent_key = 1, .transparent_key = TKEY,
};

const HmiBitmap nav_vector2_bitmap = {
    .width = 438, .height = 681,
    .pixels = (const HmiPixel *)nav_vector2_pixels,
    .has_transparent_key = 1, .transparent_key = TKEY,
};

const HmiBitmap nav_vector3_bitmap = {
    .width = 438, .height = 681,
    .pixels = (const HmiPixel *)nav_vector3_pixels,
    .has_transparent_key = 1, .transparent_key = TKEY,
};

const HmiBitmap nav_vector4_bitmap = {
    .width = 198, .height = 676,
    .pixels = (const HmiPixel *)nav_vector4_pixels,
    .has_transparent_key = 1, .transparent_key = TKEY,
};

const HmiBitmap nav_vector5_bitmap = {
    .width = 198, .height = 676,
    .pixels = (const HmiPixel *)nav_vector5_pixels,
    .has_transparent_key = 1, .transparent_key = TKEY,
};

const HmiBitmap nav_guide_bitmap = {
    .width = 64, .height = 460,
    .pixels = (const HmiPixel *)nav_guide_pixels,
    .has_transparent_key = 1, .transparent_key = TKEY,
};

const HmiBitmap mini_car_full_bitmap = {
    .width = 540, .height = 304,
    .pixels = (const HmiPixel *)mini_car_full_pixels,
    .has_transparent_key = 1, .transparent_key = TKEY,
};
