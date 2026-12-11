#!/usr/bin/env python3
"""
png_to_raw565.py — convert a PNG to a raw XRGB8888 binary for .incbin embedding.

Output is raw little-endian uint32 (XRGB8888) values, one per pixel, row-major.
HmiPixel in canvas.h is uint32_t XRGB8888: bits[23:16]=R, bits[15:8]=G, bits[7:0]=B.

Transparent pixels (alpha < 128) are written as the transparent key 0x00FF00FF
(XRGB8888 magenta — matches HMI_RGB565(255,0,255), vanishingly unlikely in real art).

The assets_large.c HmiBitmap structs must set .transparent_key = 0x00FF00FF.
"""
import argparse, sys, struct
from PIL import Image

TRANSPARENT_KEY = 0x00FF00FF  # XRGB8888 magenta

def xrgb8888(r, g, b):
    """Pack R,G,B into XRGB8888 exactly as canvas.h's HMI_RGB565(r,g,b) macro."""
    return (int(r) << 16) | (int(g) << 8) | int(b)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("png_path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-size", nargs=2, type=int, metavar=("W","H"), default=None)
    args = ap.parse_args()
    img = Image.open(args.png_path).convert("RGBA")
    if args.max_size:
        img.thumbnail(tuple(args.max_size), Image.LANCZOS)
    w, h = img.size
    with open(args.out, "wb") as f:
        for y in range(h):
            for x in range(w):
                r, g, b, a = img.getpixel((x, y))
                px = TRANSPARENT_KEY if a < 128 else xrgb8888(r, g, b)
                f.write(struct.pack("<I", px))
    print(f"{args.png_path} -> {args.out} ({w}x{h}, {w*h*4} bytes, XRGB8888)")

if __name__ == "__main__":
    sys.exit(main())
