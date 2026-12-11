/* font_sprites.S — Noto Sans Bold digit sprites, embedded via .incbin.
 *
 * Speed digits: 90×114 px XRGB8888 (Noto Sans Bold 150 pt)
 * RPM digits  : 50×64  px XRGB8888 (Noto Sans Bold  80 pt)
 * Labels      : variable size, same encoding
 *
 * Rendered by opensdv/openhmi/tools/render_font_sprites.py.
 */

    .section .rodata

/* ── Speed digits (90×114) ─────────────────────────────────────────────────── */
    .global spd_digit_0_pixels
    .balign 4
spd_digit_0_pixels: .incbin "spd_digit_0.bin"

    .global spd_digit_1_pixels
    .balign 4
spd_digit_1_pixels: .incbin "spd_digit_1.bin"

    .global spd_digit_2_pixels
    .balign 4
spd_digit_2_pixels: .incbin "spd_digit_2.bin"

    .global spd_digit_3_pixels
    .balign 4
spd_digit_3_pixels: .incbin "spd_digit_3.bin"

    .global spd_digit_4_pixels
    .balign 4
spd_digit_4_pixels: .incbin "spd_digit_4.bin"

    .global spd_digit_5_pixels
    .balign 4
spd_digit_5_pixels: .incbin "spd_digit_5.bin"

    .global spd_digit_6_pixels
    .balign 4
spd_digit_6_pixels: .incbin "spd_digit_6.bin"

    .global spd_digit_7_pixels
    .balign 4
spd_digit_7_pixels: .incbin "spd_digit_7.bin"

    .global spd_digit_8_pixels
    .balign 4
spd_digit_8_pixels: .incbin "spd_digit_8.bin"

    .global spd_digit_9_pixels
    .balign 4
spd_digit_9_pixels: .incbin "spd_digit_9.bin"

/* ── RPM digits (50×64) ────────────────────────────────────────────────────── */
    .global rpm_digit_0_pixels
    .balign 4
rpm_digit_0_pixels: .incbin "rpm_digit_0.bin"

    .global rpm_digit_1_pixels
    .balign 4
rpm_digit_1_pixels: .incbin "rpm_digit_1.bin"

    .global rpm_digit_2_pixels
    .balign 4
rpm_digit_2_pixels: .incbin "rpm_digit_2.bin"

    .global rpm_digit_3_pixels
    .balign 4
rpm_digit_3_pixels: .incbin "rpm_digit_3.bin"

    .global rpm_digit_4_pixels
    .balign 4
rpm_digit_4_pixels: .incbin "rpm_digit_4.bin"

    .global rpm_digit_5_pixels
    .balign 4
rpm_digit_5_pixels: .incbin "rpm_digit_5.bin"

    .global rpm_digit_6_pixels
    .balign 4
rpm_digit_6_pixels: .incbin "rpm_digit_6.bin"

    .global rpm_digit_7_pixels
    .balign 4
rpm_digit_7_pixels: .incbin "rpm_digit_7.bin"

    .global rpm_digit_8_pixels
    .balign 4
rpm_digit_8_pixels: .incbin "rpm_digit_8.bin"

    .global rpm_digit_9_pixels
    .balign 4
rpm_digit_9_pixels: .incbin "rpm_digit_9.bin"

/* ── Unit labels ───────────────────────────────────────────────────────────── */
    .global spd_kmh_pixels
    .balign 4
spd_kmh_pixels: .incbin "spd_kmh.bin"

    .global rpm_lbl_pixels
    .balign 4
rpm_lbl_pixels: .incbin "rpm_lbl.bin"
