#!/usr/bin/env bash
# build_cc_vecu_tricore.sh — build the CruiseControl ECU binary for QEMU's KIT_AURIX_TC277_TRB
# (AURIX TriCore TC277). Compiles the REAL, unmodified Application-layer source
# (06_src/Application/CruiseControl/CruiseControl.c) and its Phase 4 RTE stubs
# (06_src/RTE/Rte_CC_Controller.c) — the same files the ARM926 cc_vecu target builds — against
# this board's own startup/linker script. Only main.c differs (no UART on this board; see its
# header comment).
set -euo pipefail
cd "$(dirname "$0")"

TRICORE_GCC="${TRICORE_GCC:-$HOME/aurix-gcc/bin/tricore-elf-gcc}"
command -v "$TRICORE_GCC" >/dev/null 2>&1 || { echo "$TRICORE_GCC not found"; exit 1; }

"$TRICORE_GCC" -O2 -g -Wall -Wextra -Wno-unused-parameter -nostartfiles \
    -I../../06_src/include -I../../06_src/BSW/ComStack -I../../06_src/RTE \
    -I../../06_src/Application/CruiseControl \
    startup_tc277.S main.c \
    ../../06_src/BSW/ComStack/Can_Com.c ../../06_src/Application/CruiseControl/CruiseControl.c \
    ../../06_src/RTE/Rte_CC_Controller.c \
    -T tc277.ld \
    -o cc_vecu_tricore.elf

echo "Built: $(pwd)/cc_vecu_tricore.elf ($(du -sh cc_vecu_tricore.elf | cut -f1))"
