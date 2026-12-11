#!/usr/bin/env bash
# build_ic_hil.sh — build the Embest Sabre Lite HIL instrument-cluster binary
# (Linux userspace, iMX6 ARM, real /dev/fb0 + can0) against the SAME
# ic_layout.c/can_decode.c used by the QEMU SIL target, swapping in
# main_hil.c + backend_fbdev.c instead of main.c/backend_ram.c/ramfb.c.
set -euo pipefail
cd "$(dirname "$0")"

OPENHMI="$(cd "$(pwd)/../../../../opensdv/openhmi" && pwd)"
VMCAL="$(cd "$(pwd)/../../../../opensdv/vmcal" && pwd)"
TOOLCHAIN_BIN="$HOME/timesys/i_MX6QSABRELite/toolchain/bin"
CC="$TOOLCHAIN_BIN/armv7l-timesys-linux-gnueabi-gcc"
PYQT="/media/anand/WD BLACK/projects2/PyQtClusterDemo/Images"
RAW565="$OPENHMI/tools/png_to_raw565.py"
RENDER_SPRITES="$OPENHMI/tools/render_font_sprites.py"

command -v "$CC" >/dev/null 2>&1 || { echo "$CC not found"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 not found"; exit 1; }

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

if [[ ! -f spd_digit_0.bin || "$RENDER_SPRITES" -nt spd_digit_0.bin ]]; then
    echo "Rendering font sprites..."
    python3 "$RENDER_SPRITES" --out-dir .
fi

"$CC" -std=gnu99 -O2 -g -Wall -Wno-unused-parameter \
    -I"$OPENHMI" -I"$VMCAL" -I. \
    main_hil.c can_decode.c someip_udp_recv.c \
    ic_layout.c \
    assets_large.S assets_large.c \
    font_sprites.S font_sprites.c \
    "$OPENHMI/canvas.c" "$OPENHMI/text.c" "$OPENHMI/widgets.c" \
    "$OPENHMI/backend_fbdev.c" \
    "$OPENHMI/deck.c" "$OPENHMI/bitmap.c" \
    "$OPENHMI/animation.c" \
    "$OPENHMI/zone.c" "$OPENHMI/telltale.c" \
    "$OPENHMI/chime_player.c" "$OPENHMI/chimes_catalog.c" "$OPENHMI/tests/audio_stub.c" \
    "$OPENHMI/pyqt_cluster_layout.c" "$OPENHMI/pyqt_cluster_icons.c" \
    -static -lm -lpthread \
    -o ic_hil_openhmi

echo "Built: $(pwd)/ic_hil_openhmi ($(du -sh ic_hil_openhmi | cut -f1))"
