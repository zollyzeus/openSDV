#!/usr/bin/env python3
"""
render_font_sprites.py — render digit sprites from Noto Sans Bold (the
font PyQtClusterDemo's HFBUBU falls back to on this Ubuntu system).

Outputs raw XRGB8888 .bin files for .incbin embedding in font_sprites.S.
Each file has a fixed cell size so all digits are the same dimensions.

Usage:
    python3 render_font_sprites.py --out-dir <dir>
"""
import argparse, struct, os, sys
from PIL import Image, ImageFont, ImageDraw

FONT_FILE = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
TRANSPARENT_KEY = 0x00FF00FF  # XRGB8888 magenta

def xrgb8888(r, g, b):
    return (int(r) << 16) | (int(g) << 8) | int(b)

def render_text_on_canvas(text, font_size, cell_w, cell_h,
                           fg=(71, 71, 63), bg=(225, 225, 225), padding=2):
    """
    Render text centered in a cell_w × cell_h canvas, pre-blended over bg.

    Anti-aliased edge pixels are blended between fg and bg so they render
    correctly when blitted over the warm-grey PyQtClusterDemo background.
    Fully-transparent pixels (alpha==0) are stored as TRANSPARENT_KEY so
    hmi_draw_bitmap_alpha skips them (no grey bleed onto nav/car/music art).

    Returns raw XRGB8888 bytes.
    """
    font = ImageFont.truetype(FONT_FILE, font_size)
    dummy = Image.new("RGBA", (4000, 2000), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), text, font=font)
    glyph_w = bbox[2] - bbox[0]
    glyph_h = bbox[3] - bbox[1]

    off_x = (cell_w - glyph_w) // 2 - bbox[0]
    off_y = (cell_h - glyph_h) // 2 - bbox[1]

    canvas = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
    draw2 = ImageDraw.Draw(canvas)
    draw2.text((off_x, off_y), text, font=font, fill=fg + (255,))

    out = bytearray()
    for y in range(cell_h):
        for x in range(cell_w):
            r, g, b, a = canvas.getpixel((x, y))
            if a == 0:
                # Fully transparent → transparent key (skipped by bitmap draw)
                px = TRANSPARENT_KEY
            else:
                # Blend fg over bg using per-pixel alpha for smooth antialiasing
                t = a / 255.0
                rb = int(fg[0] * t + bg[0] * (1 - t))
                gb = int(fg[1] * t + bg[1] * (1 - t))
                bb = int(fg[2] * t + bg[2] * (1 - t))
                px = xrgb8888(rb, gb, bb)
            out += struct.pack("<I", px)
    return bytes(out)

def measure_max_cell(chars, font_size, padding=2):
    """Return (max_w, max_h) across all chars with given padding."""
    font = ImageFont.truetype(FONT_FILE, font_size)
    dummy = Image.new("RGBA", (4000, 2000), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    max_w, max_h = 0, 0
    for ch in chars:
        bb = draw.textbbox((0, 0), ch, font=font)
        max_w = max(max_w, bb[2] - bb[0] + padding * 2)
        max_h = max(max_h, bb[3] - bb[1] + padding * 2)
    return max_w, max_h

def write_bin(path, data):
    with open(path, "wb") as f:
        f.write(data)
    kb = len(data) / 1024
    print(f"  {os.path.basename(path)}: {len(data)//4} pixels, {kb:.1f} KB")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=".", help="directory for .bin output files")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    DIGITS = "0123456789"

    # ── Speed digits: Noto Sans Bold 150pt ───────────────────────────────────
    SPD_PT = 150
    spd_w, spd_h = measure_max_cell(DIGITS, SPD_PT)
    print(f"Speed sprites (pt={SPD_PT}): cell {spd_w}×{spd_h}")
    for d in DIGITS:
        data = render_text_on_canvas(d, SPD_PT, spd_w, spd_h)
        write_bin(os.path.join(args.out_dir, f"spd_digit_{d}.bin"), data)

    # ── RPM digits: Noto Sans Bold 100pt (secondary stat, same family as speed) ──
    RPM_PT = 100
    rpm_w, rpm_h = measure_max_cell(DIGITS, RPM_PT)
    print(f"\nRPM sprites (pt={RPM_PT}): cell {rpm_w}×{rpm_h}")
    for d in DIGITS:
        data = render_text_on_canvas(d, RPM_PT, rpm_w, rpm_h)
        write_bin(os.path.join(args.out_dir, f"rpm_digit_{d}.bin"), data)

    # ── Unit labels ───────────────────────────────────────────────────────────
    print("\nUnit labels:")
    labels = [
        ("spd_kmh",  "km/h", 30, (71, 71, 63)),
        ("rpm_lbl",  "rpm",  30, (71, 71, 63)),
    ]
    for name, text, pt, fg in labels:
        font = ImageFont.truetype(FONT_FILE, pt)
        dummy = Image.new("RGBA", (4000, 500), (0, 0, 0, 0))
        draw = ImageDraw.Draw(dummy)
        bb = draw.textbbox((0, 0), text, font=font)
        w = bb[2] - bb[0] + 4
        h = bb[3] - bb[1] + 4
        data = render_text_on_canvas(text, pt, w, h, fg=fg)
        write_bin(os.path.join(args.out_dir, f"{name}.bin"), data)
        # save cell size as a small txt so C code can read it
        with open(os.path.join(args.out_dir, f"{name}.size"), "w") as f:
            f.write(f"{w} {h}\n")

    # Print C constant summary
    print(f"\n// C constants for font_sprites.h:")
    print(f"#define SPD_DIGIT_W  {spd_w}")
    print(f"#define SPD_DIGIT_H  {spd_h}")
    print(f"#define RPM_DIGIT_W  {rpm_w}")
    print(f"#define RPM_DIGIT_H  {rpm_h}")

if __name__ == "__main__":
    sys.exit(main())
