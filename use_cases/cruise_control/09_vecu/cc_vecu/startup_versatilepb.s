/* startup_versatilepb.s — minimal ARM926EJ-S startup for QEMU versatilepb
 * QEMU -kernel loads ELF at VMA and jumps to entry point in ARM mode.
 * r0=0, r1=machine_type, r2=atags  (ignored here)
 */
        .section .text.startup,"ax",%progbits
        .global  _start
        .arm

_start:
        /* Set up stack pointer */
        ldr     sp, =_stack_top

        /* Zero BSS */
        ldr     r4, =_bss_start
        ldr     r5, =_bss_end
        mov     r6, #0
.zero_loop:
        cmp     r4, r5
        strlt   r6, [r4], #4
        blt     .zero_loop

        /* Call main */
        bl      main

        /* Should never return */
.hang:  b       .hang
