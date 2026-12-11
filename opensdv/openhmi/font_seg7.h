#pragma once
#include "canvas.h"

/*
 * 7-segment style large number renderer.
 * Draws digits 0-9 and '-' using filled rectangles — no bitmap data needed,
 * scales to any size, looks like a real automotive digital display.
 *
 * Geometry for one digit cell:
 *   seg_w  = total cell width  (recommend: 60-120 px)
 *   seg_h  = total cell height (recommend: 100-200 px)
 *   thick  = segment thickness (recommend: seg_w / 8)
 */
void hmi_seg7_digit(HmiCanvas *c, int x, int y, int seg_w, int seg_h, int thick,
                    char digit, HmiPixel on_color, HmiPixel off_color);

/*
 * Draw an integer value right-aligned in a field of `field_digits` digit cells.
 * x,y = top-left of the first (leftmost) digit cell.
 * Leading cells show dim zeros when dim_lead=1, blank when dim_lead=0.
 */
void hmi_seg7_int(HmiCanvas *c, int x, int y, int seg_w, int seg_h, int thick,
                  int value, int field_digits,
                  HmiPixel on_color, HmiPixel off_color, int dim_lead);

/*
 * Draw a floating-point value with one decimal place (e.g. "180.5").
 * decimal_dot_w = width of the dot column between integer and decimal parts.
 */
void hmi_seg7_float1(HmiCanvas *c, int x, int y, int seg_w, int seg_h, int thick,
                     float value, int int_digits,
                     HmiPixel on_color, HmiPixel off_color, int dim_lead);

/* Total pixel width of a seg7 field (integer): field_digits * (seg_w + gap). */
int hmi_seg7_field_width(int seg_w, int field_digits);
