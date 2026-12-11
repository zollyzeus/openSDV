/* virt.ld — linker script for Cortex-A15 / QEMU arm virt
 * QEMU -kernel loads ELF at VMA and jumps to entry point in ARM mode.
 * virt RAM starts at 0x40000000 (128 MB allocated via -m 128).
 */
ENTRY(_start)

MEMORY {
    RAM (rwx) : ORIGIN = 0x40000000, LENGTH = 112M
}

SECTIONS {
    .text 0x40000000 : {
        *(.text.startup)
        *(.text*)
        *(.rodata*)
        . = ALIGN(4);
        _text_end = .;
    } > RAM

    .data : {
        _data_start = .;
        *(.data*)
        . = ALIGN(4);
        _data_end = .;
    } > RAM

    .bss : {
        _bss_start = .;
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
        _bss_end = .;
    } > RAM
}

PROVIDE(end = _bss_end);

/* Stack below framebuffer */
_stack_top = 0x47000000;

/* Framebuffer: 1920x720x4 = 5 529 600 B (~5.3 MB, XRGB8888), well within 128 MB RAM */
_fb_base   = 0x47100000;
