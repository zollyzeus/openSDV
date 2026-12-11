/* versatilepb.ld — linker script for ARM926EJ-S / QEMU versatilepb
 * QEMU loads kernel ELF at VMA; versatilepb RAM starts at 0x00000000 (128 MB)
 * QEMU boot stub jumps to 0x00010000 for -kernel ELF images.
 */
ENTRY(_start)

MEMORY {
    RAM (rwx) : ORIGIN = 0x00010000, LENGTH = 64M
}

SECTIONS {
    .text 0x00010000 : {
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

/* Heap-end symbol for newlib's sbrk() (used by snprintf float formatting) */
PROVIDE(end = _bss_end);

/* Stack at 64 MB mark */
_stack_top = 0x04000000;

/* Framebuffer at 80 MB — well past code and stack, still in 128 MB RAM */
_fb_base   = 0x05000000;
