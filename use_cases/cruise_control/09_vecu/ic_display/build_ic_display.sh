#!/usr/bin/env bash
# build_ic_display.sh — build the bare-metal Instrument Cluster ECU binary
# (Cortex-A15 / QEMU arm virt) against opensdv/openhmi + osek + vmcal.
set -euo pipefail
cd "$(dirname "$0")"

OPENHMI="$(cd "$(pwd)/../../../../opensdv/openhmi" && pwd)"
OSEK="$(cd "$(pwd)/../../../../opensdv/osek" && pwd)"
VMCAL="$(cd "$(pwd)/../../../../opensdv/vmcal" && pwd)"
PYQT="/media/anand/WD BLACK/projects2/PyQtClusterDemo/Images"
RAW565="$OPENHMI/tools/png_to_raw565.py"
RENDER_SPRITES="$OPENHMI/tools/render_font_sprites.py"

command -v arm-none-eabi-gcc >/dev/null 2>&1 || { echo "arm-none-eabi-gcc not found"; exit 1; }
command -v python3            >/dev/null 2>&1 || { echo "python3 not found"; exit 1; }

# ── Convert large PNGs to raw RGB565 binaries (skipped if already up-to-date) ──────────────
convert_if_needed() {
    local src="$1" out="$2" extra="${3:-}"
    if [[ ! -f "$out" || "$src" -nt "$out" ]]; then
        python3 "$RAW565" "$src" --out "$out" $extra
    fi
}

convert_if_needed "$PYQT/road surface.png" nav_road_surface.bin
convert_if_needed "$PYQT/Vector 2.png"     nav_vector2.bin
convert_if_needed "$PYQT/Vector 3.png"     nav_vector3.bin
convert_if_needed "$PYQT/guide.png"        nav_guide.bin
convert_if_needed "$PYQT/mini car.png"     mini_car.bin

# ── Render Noto Sans Bold digit sprites (skipped if already up-to-date) ────
if [[ ! -f spd_digit_0.bin || "$RENDER_SPRITES" -nt spd_digit_0.bin ]]; then
    echo "Rendering font sprites..."
    python3 "$RENDER_SPRITES" --out-dir .
fi

# ── Compile ─────────────────────────────────────────────────────────────────────────────────
arm-none-eabi-gcc -mcpu=cortex-a15 -marm -mfloat-abi=soft -O2 -g \
    -Wall -Wextra -Wno-unused-parameter -ffreestanding -nostartfiles \
    -ffunction-sections -fdata-sections \
    -I"$OPENHMI" -I"$OSEK" -I"$VMCAL" -I. \
    startup_versatilepb.s uart.c ramfb.c \
    can_decode.c someip_recv.c \
    ic_layout.c tasks.c main.c \
    assets_large.S assets_large.c \
    font_sprites.S font_sprites.c \
    "$OSEK/Os.c" \
    "$VMCAL/Mcu.c" "$VMCAL/Uart_Mcal.c" "$VMCAL/Can_Mcal.c" "$VMCAL/Eth_Mcal.c" \
    "$OPENHMI/canvas.c" "$OPENHMI/text.c" "$OPENHMI/widgets.c" \
    "$OPENHMI/backend_ram.c" \
    "$OPENHMI/deck.c" "$OPENHMI/bitmap.c" \
    "$OPENHMI/animation.c" \
    "$OPENHMI/zone.c" "$OPENHMI/telltale.c" \
    "$OPENHMI/chime_player.c" "$OPENHMI/chimes_catalog.c" "$OPENHMI/audio.c" \
    "$OPENHMI/pyqt_cluster_layout.c" "$OPENHMI/pyqt_cluster_icons.c" \
    -T virt.ld \
    --specs=nano.specs --specs=nosys.specs -lm \
    -Wl,-u,_printf_float \
    -Wl,--gc-sections -Wl,-Map=ic_display.map \
    -o ic_display.elf

echo "Built: $(pwd)/ic_display.elf ($(du -sh ic_display.elf | cut -f1))"
