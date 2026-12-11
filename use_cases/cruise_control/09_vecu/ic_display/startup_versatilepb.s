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

        /* BSS is already zeroed by QEMU on RAM allocation — skip the
         * word-by-word zero loop which burns ~60 s in TCG single-thread
         * when s_back_buf occupies 5.3 MB of BSS.  QEMU -kernel loads
         * into freshly-zeroed guest RAM, so the C guarantee holds. */

        /* Call main */
        bl      main

        /* Should never return */
.hang:  b       .hang
