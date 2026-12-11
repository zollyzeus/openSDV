#!/usr/bin/env bash
# build_cc_vecu.sh — build the bare-metal CruiseControl ECU binary (ARM926EJ-S / versatilepb).
# Phase B-CC: direct CAN via kvaser_pci (SJA1000, versatilepb VPB PCI), UART fallback retained.
set -euo pipefail
cd "$(dirname "$0")"

VMCAL="$(cd "$(pwd)/../../../../opensdv/vmcal" && pwd)"

command -v arm-none-eabi-gcc >/dev/null 2>&1 || { echo "arm-none-eabi-gcc not found"; exit 1; }

arm-none-eabi-gcc -mcpu=arm926ej-s -marm -O2 -g \
    -Wall -Wextra -Wno-unused-parameter -ffreestanding -nostartfiles \
    -ffunction-sections -fdata-sections \
    -DCAN_MACHINE_VERSATILEPB \
    -I../../06_src/include -I../../06_src/BSW/ComStack -I../../06_src/RTE \
    -I../../06_src/Application/CruiseControl -I"$VMCAL" \
    startup_versatilepb.s uart.c cc_can.c main.c \
    ../../06_src/BSW/ComStack/Can_Com.c ../../06_src/Application/CruiseControl/CruiseControl.c \
    ../../06_src/RTE/Rte_CC_Controller.c \
    "$VMCAL/Can_Mcal.c" \
    -T versatilepb.ld \
    --specs=nano.specs --specs=nosys.specs -lm \
    -Wl,-u,_printf_float \
    -Wl,--gc-sections -Wl,-Map=cc_vecu.map \
    -o cc_vecu.elf

echo "Built: $(pwd)/cc_vecu.elf ($(du -sh cc_vecu.elf | cut -f1))"
